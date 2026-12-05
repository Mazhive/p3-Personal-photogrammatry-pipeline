# FILE: install_deps.py
import subprocess
import sys
import platform
import os

def _has_display():
    try:
        if os.name == 'nt':
            return True
        return bool(os.environ.get("DISPLAY")) or bool(os.environ.get("WAYLAND_DISPLAY"))
    except Exception:
        return False

def _prompt_docker_gui():
    import tkinter as tk
    root = tk.Tk(); root.withdraw()
    dlg = tk.Toplevel(root)
    dlg.title("Docker benodigd")
    dlg.geometry("500x200")
    dlg.resizable(False, False)
    tk.Label(dlg, text="🐳 Docker is niet geïnstalleerd!", font=("Arial", 14, "bold")).pack(pady=(15, 5))
    tk.Label(dlg, text="De P3 Pipeline heeft Docker nodig.\n"
                        "Installeer Docker Desktop handmatig en klik op 'Controleren'.",
             justify="center", wraplength=460).pack(pady=5)
    result = {"ok": False}
    def do_ok():
        result["ok"] = True; dlg.destroy(); root.destroy()
    tk.Button(dlg, text="✅ Controleren", command=do_ok,
              width=18, height=2, bg="#4CAF50", fg="white", font=("Arial", 10, "bold")).pack(pady=15)
    dlg.protocol("WM_DELETE_WINDOW", do_ok)
    root.wait_window(dlg)
    return result["ok"]

def _check_docker():
    try:
        subprocess.run(["docker", "--version"], capture_output=True, check=True)
        return True
    except (FileNotFoundError, subprocess.CalledProcessError):
        return False

def prompt_docker():
    print("\n⚠️  Docker is niet geïnstalleerd.")
    print("📥 Installeer Docker Desktop handmatig:")
    if os.name == 'nt':
        print("   Download: https://docs.docker.com/desktop/setup/install/windows-install/")
    else:
        print("   sudo apt install docker.io")
    print()

    try:
        if _has_display():
            _prompt_docker_gui()
        else:
            input("Druk op Enter als Docker is geïnstalleerd...")
    except Exception:
        input("Druk op Enter als Docker is geïnstalleerd...")

    if _check_docker():
        print("✅ Docker is beschikbaar!")
        return True
    else:
        print("⚠️ Docker nog niet gevuld. Je kunt het later installeren.")
        print("   De pipeline werkt pas als Docker geïnstalleerd is.")
        return False

def install_from_file(filename):
    print(f"📦 Installeren van dependencies uit {filename}...")
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", filename])
        print(f"✅ Installatie van {filename} voltooid.")
    except Exception as e:
        print(f"❌ Fout bij installatie: {e}")

def main():
    system = platform.system().lower()
    print(f"🚀 P3 Pipeline Installer - Gedetecteerd systeem: {system.capitalize()}")
    print("-" * 50)

    if system == "windows":
        install_from_file("dep.win.txt")
    elif system == "linux":
        install_from_file("dep.lin.txt")
    else:
        print("⚠️ Onbekend systeem. Handmatige installatie vereist.")

    print("-" * 50)
    print("🐳 Docker controle...")

    if _check_docker():
        print("✅ Docker is beschikbaar!")
    else:
        prompt_docker()

    print("-" * 50)
    print("🏁 Gereed!")

if __name__ == "__main__":
    main()
