# FILE: worker.py
from PyQt6.QtCore import QThread, pyqtSignal
import subprocess
import os
import signal
import sys
import datetime
from steps import analyze_code

def get_binary_env():
    """
    Genereert de juiste omgevingsvariabelen voor de binaries.
    Zorgt ervoor dat QT_QPA_PLATFORM correct staat voor het huidige OS
    om 'xcb' fouten op Windows te voorkomen.
    """
    env = os.environ.copy()
    
    # OS Check voor Qt Platform
    if os.name == 'nt': # Windows
        env["QT_QPA_PLATFORM"] = "windows"
        # Op Windows voegen we de lib-map toe aan de PATH voor DLL-resolutie
    else: # Linux / WSL
        env["QT_QPA_PLATFORM"] = "xcb"
    
    bundle_lib = os.environ.get("VV_BUNDLE_LIB_DIR", "")
    if bundle_lib and os.path.isdir(bundle_lib):
        if os.name != 'nt':
            # Linux specifieke bibliotheek paden
            ld_path = env.get("LD_LIBRARY_PATH", "")
            env["LD_LIBRARY_PATH"] = f"{bundle_lib}:{ld_path}" if ld_path else bundle_lib
        else:
            # Windows specifieke paden voor de lib map
            path_env = env.get("PATH", "")
            env["PATH"] = f"{bundle_lib};{path_env}" if path_env else bundle_lib
            
    return env

class PipelineWorker(QThread):
    log_signal = pyqtSignal(str)
    docker_signal = pyqtSignal(str)
    progress_signal = pyqtSignal(int)
    finished_signal = pyqtSignal(int)

    def __init__(self, steps, log_file=None):
        super().__init__()
        self.steps = steps
        self.current_proc = None
        self.is_killed = False
        self.log_file = log_file
        if log_file:
            os.makedirs(os.path.dirname(log_file), exist_ok=True)
            with open(log_file, 'w', encoding='utf-8') as f:
                f.write(f"Pipeline Debug Log - {datetime.datetime.now()}\n")
                f.write("="*60 + "\n")

    def stop(self):
        """Geforceerde Safe Stop: stopt lokale binaries én Docker containers."""
        self.is_killed = True
        
        # Stop Docker indien actief (forceer verwijdering, nodig na OOM)
        try:
            subprocess.run(["docker", "rm", "-f", "vv_engine"], 
                           stdout=subprocess.DEVNULL, 
                           stderr=subprocess.DEVNULL, 
                           timeout=5)
            self.log_signal.emit("🛑 Docker container 'vv_engine' geforceerd verwijderd.")
            self._write_log("🛑 Docker container 'vv_engine' geforceerd verwijderd.")
        except:
            pass

        # Stop lokaal proces
        if self.current_proc:
            try:
                if os.name == 'nt':
                    # Windows proces beëindigen
                    subprocess.run(['taskkill', '/F', '/T', '/PID', str(self.current_proc.pid)], 
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    # Linux procesgroep beëindigen
                    os.killpg(os.getpgid(self.current_proc.pid), signal.SIGTERM)
            except:
                pass

    def _write_log(self, text):
        if self.log_file:
            try:
                with open(self.log_file, 'a', encoding='utf-8') as f:
                    f.write(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] {text}\n")
            except:
                pass

    def run(self):
        total = len(self.steps)
        for i, (name, task, params) in enumerate(self.steps):
            if self.is_killed:
                break

            self.log_signal.emit(f"🚀 STAP {i+1}: {name}")
            self._write_log(f"🚀 STAP {i+1}: {name}")
            
            if callable(task):
                def _log_wrapper(txt):
                    self.log_signal.emit(txt)
                    self._write_log(txt)
                try:
                    code = task(params, _log_wrapper)
                except Exception as e:
                    self.log_signal.emit(f"❌ Fout in Python-taak: {e}")
                    self._write_log(f"❌ Fout in Python-taak: {e}")
                    code = 1
            else:
                meta = params or {}
                wd = meta.get("_work_dir", "")

                # Pre-flight: controleer of input bestanden bestaan
                for inp in meta.get("inputs", []):
                    full = os.path.join(wd, inp) if wd else inp
                    if os.path.exists(full):
                        sz = os.path.getsize(full) if os.path.isfile(full) else 0
                        label = f" ({sz/1024/1024:.1f} MB)" if sz else ""
                        self.log_signal.emit(f"   ✅ Input: {inp}{label}")
                        self._write_log(f"OK: Input {full}{label}")
                    else:
                        self.log_signal.emit(f"   ⚠️  Input ontbreekt: {inp}")
                        self._write_log(f"WARNING: Input {full} ontbreekt")

                try:
                    env = get_binary_env()
                    creation_flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0

                    self.log_signal.emit(f"🐚 {task}")
                    self._write_log(f"🐚 {task}")

                    self.current_proc = subprocess.Popen(
                        task, shell=True,
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        text=True, env=env,
                        creationflags=creation_flags,
                        preexec_fn=None if os.name == 'nt' else os.setsid
                    )

                    for line in self.current_proc.stdout:
                        if self.is_killed:
                            break
                        stripped = line.strip()
                        self.docker_signal.emit(stripped)
                        self._write_log(stripped)

                    self.current_proc.wait()
                    code = self.current_proc.returncode

                    # Exit code analyse
                    self.log_signal.emit(analyze_code(code))
                    self._write_log(analyze_code(code))

                    # Post-flight: controleer output bestanden
                    if code == 0:
                        for out in meta.get("outputs", []):
                            full = os.path.join(wd, out) if wd else out
                            if os.path.exists(full):
                                sz = os.path.getsize(full) if os.path.isfile(full) else 0
                                self.log_signal.emit(f"   ✅ Output: {out} ({sz/1024/1024:.1f} MB)")
                                self._write_log(f"OK: Output {full} ({sz/1024/1024:.1f} MB)")
                            else:
                                self.log_signal.emit(f"   ❌ Output ontbreekt: {out}")
                                self._write_log(f"ERROR: Output {full} ontbreekt")
                except Exception as e:
                    self.log_signal.emit(f"❌ Fout bij uitvoeren binary: {e}")
                    self._write_log(f"❌ Exception: {e}")
                    code = 1

            if code != 0:
                self.finished_signal.emit(code if not self.is_killed else -1)
                return

            self.progress_signal.emit(int(((i + 1) / total) * 100))

        self.finished_signal.emit(0 if not self.is_killed else -1)