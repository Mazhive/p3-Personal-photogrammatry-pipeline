# FILE: utils.py
import os, shutil, glob, subprocess
from datetime import datetime

def fix_colmap_texts(sparse_path, work_dir, log_callback, cam_mode="PINHOLE"):
    """Dwingt camera's naar PINHOLE model voor OpenMVS compatibiliteit."""
    cam_file = os.path.join(sparse_path, "cameras.txt")
    if os.path.exists(cam_file):
        try:
            if not os.path.exists(cam_file + ".bak"):
                shutil.copyfile(cam_file, cam_file + ".bak")
            with open(cam_file, "r") as f:
                lines = f.readlines()
            new_lines = []
            patched_count = 0
            for line in lines:
                if line.startswith("#") or not line.strip():
                    new_lines.append(line)
                    continue
                parts = line.strip().split()
                if len(parts) < 5: continue
                cid, model, width, height = parts[0], parts[1], parts[2], parts[3]
                params = parts[4:]
                fx = fy = cx = cy = None
                if model == "PINHOLE" or model in ["OPENCV", "FULL_OPENCV"]:
                    if len(params) >= 4: fx, fy, cx, cy = params[0], params[1], params[2], params[3]
                elif model in ["SIMPLE_PINHOLE", "SIMPLE_RADIAL", "RADIAL"]:
                    if len(params) >= 3:
                        fx = fy = params[0]
                        cx, cy = params[1], params[2]
                if all(v is not None for v in [fx, fy, cx, cy]):
                    new_lines.append(f"{cid} PINHOLE {width} {height} {fx} {fy} {cx} {cy}\n")
                    patched_count += 1
                else:
                    new_lines.append(line)
            with open(cam_file, "w") as f:
                f.writelines(new_lines)
            log_callback(f"✅ Cameras.txt: {patched_count} camera's genormaliseerd naar PINHOLE.")
        except Exception as e:
            log_callback(f"❌ Camera fix fout: {e}")

    img_file = os.path.join(sparse_path, "images.txt")
    if os.path.exists(img_file):
        try:
            with open(img_file, "r") as f:
                lines = f.readlines()
            new_lines = []
            for line in lines:
                if line.startswith("#") or not line.strip():
                    new_lines.append(line)
                    continue
                parts = line.strip().split()
                if len(parts) >= 10:
                    parts[9] = os.path.basename(parts[9])
                    new_lines.append(" ".join(parts) + "\n")
                else:
                    new_lines.append(line)
            with open(img_file, "w") as f:
                f.writelines(new_lines)
            log_callback("✅ Images.txt: Paden opgeschoond voor Docker.")
        except Exception as e:
            log_callback(f"❌ Images patch fout: {e}")

def _win_to_wsl_path(win_path):
    drive_letter, rest = os.path.splitdrive(win_path)
    if not drive_letter:
        drive_letter = os.path.splitdrive(os.getcwd())[0]
        rest = win_path
    drive = drive_letter[0].lower()
    rest = rest.replace(os.sep, '/').lstrip('/')
    return f"/mnt/{drive}/{rest}"

def run_av_export_task(params, log_callback):
    work_dir, photo_src_dir = params["work_dir"], params["photo_dir"]
    temp_export = os.path.join(work_dir, "temp_av")
    os.makedirs(temp_export, exist_ok=True)

    if os.name == 'nt':
        try:
            subprocess.run(["wsl", "--version"], capture_output=True, check=True)
        except (FileNotFoundError, subprocess.CalledProcessError):
            log_callback("❌ WSL niet gevonden. Voer 'wsl --update' of 'wsl --install' uit in PowerShell (Admin).")
            return 1

        wsl_cwd = _win_to_wsl_path(os.path.abspath("."))
        wsl_sfm = _win_to_wsl_path(os.path.abspath(params["sfm_file"]))
        wsl_out = _win_to_wsl_path(os.path.abspath(temp_export))
        wsl_bin = f"{params['bin_dir']}/aliceVision_exportColmap"

        check = subprocess.run(
            ["wsl", "-e", "sh", "-c", f"cd '{wsl_cwd}' && test -f '{wsl_bin}'"],
            capture_output=True, text=True
        )
        if check.returncode != 0:
            log_callback(f"🔍 DEBUG: CWD in WSL = {wsl_cwd}")
            log_callback(f"🔍 DEBUG: verwacht bestand = {wsl_cwd}/{wsl_bin}")
            log_callback(f"🔍 DEBUG: lib map = {wsl_cwd}/{params['lib_dir']}")
            log_callback("❌ Kan aliceVision_exportColmap niet vinden in WSL. Check of de paden kloppen.")
            return 1

        wsl_cmd = (
            f"cd '{wsl_cwd}' && "
            f"ALICEVISION_ROOT='{os.path.dirname(params['bin_dir'].rstrip('/'))}' "
            f"LD_LIBRARY_PATH=\"{params['lib_dir']}:$LD_LIBRARY_PATH\" "
            f"'{wsl_bin}' -i '{wsl_sfm}' -o '{wsl_out}'"
        )
        proc = subprocess.Popen(
            ["wsl", "-e", "sh", "-c", wsl_cmd],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
        )
    else:
        env = os.environ.copy()
        env["ALICEVISION_ROOT"] = os.path.dirname(params["bin_dir"].rstrip("/"))
        env["LD_LIBRARY_PATH"] = f"{params['lib_dir']}:{env.get('LD_LIBRARY_PATH', '')}"
        cmd = f"'{params['bin_dir']}/aliceVision_exportColmap' -i '{params['sfm_file']}' -o '{temp_export}'"
        proc = subprocess.Popen(cmd, shell=True, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    for line in proc.stdout:
        log_callback(line.strip())
    proc.wait()
    if proc.returncode != 0: return proc.returncode
    target_sparse, target_images = os.path.join(work_dir, "sparse"), os.path.join(work_dir, "images")
    os.makedirs(target_sparse, exist_ok=True); os.makedirs(target_images, exist_ok=True)
    for root, _, files in os.walk(temp_export):
        if "cameras.txt" in files:
            for f in files: shutil.copy2(os.path.join(root, f), os.path.join(target_sparse, f))
    for img in os.listdir(photo_src_dir):
        if img.lower().endswith((".jpg", ".jpeg", ".png")):
            shutil.copy2(os.path.join(photo_src_dir, img), os.path.join(target_images, img))
    shutil.rmtree(temp_export, ignore_errors=True)
    return 0

def scan_sfm_files(cache_dir):
    """Scant de opgegeven map recursief op .sfm en .abc bestanden."""
    results = []
    if os.path.exists(cache_dir):
        # FIX: Zoek direct in de cache_dir en dieper, niet alleen in een submap 'MeshroomCache'
        pattern_sfm = os.path.join(cache_dir, "**", "*.sfm")
        pattern_abc = os.path.join(cache_dir, "**", "*.abc")
        files = glob.glob(pattern_sfm, recursive=True) + glob.glob(pattern_abc, recursive=True)
        files.sort(key=os.path.getmtime, reverse=True)
        for f in files:
            mtime = datetime.fromtimestamp(os.path.getmtime(f)).strftime("%m-%d %H:%M")
            results.append((f"[{mtime}] {os.path.basename(f)}", f))
    return results

def extract_vertex_count(ply_file):
    """Leest PLY header in binaire modus om vertex count te extraheren (FIX voor V0)."""
    if not ply_file or not os.path.exists(ply_file): return 0
    try:
        import time
        for _ in range(15): # Wachten op NC sync
            if os.path.getsize(ply_file) > 0: break
            time.sleep(0.5)
        with open(ply_file, 'rb') as f:
            header = f.read(1024).decode('ascii', errors='ignore')
            for line in header.split('\n'):
                if 'element vertex' in line:
                    return int(line.strip().split()[-1])
                if 'end_header' in line: break
    except: pass
    return 0

def format_vertex_count(count):
    if count >= 1000000: return f"V{count/1000000:.1f}M"
    elif count >= 1000: return f"V{count/1000:.0f}K"
    return f"V{count}"