#!/usr/bin/env python3
# FILE: start.py
import os
import subprocess
import sys
import shutil
import logging
import configparser
import hashlib
import tempfile
import itertools
import threading
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

# Importeer de eigen modules
import md5sum
import xz
import asset_cache

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
COMPRESSED_DIR = os.path.join(BASE_DIR, "assets_compressed")
LIB_DIR = os.path.join(BASE_DIR, "lib")
SHARE_DIR = os.path.join(BASE_DIR, "share", "aliceVision")

CONFIG_FILE = os.path.join(BASE_DIR, "config.ini")
_config = configparser.ConfigParser()
_config.read(CONFIG_FILE)
ASSET_SOURCE_URL = _config.get(
    "ASSET_SOURCE",
    "base_url",
    fallback="https://caribeplumbing.com/owncloud/index.php/s/PpGI1Y46DnkZCDq/download",
).rstrip("?")
AUTO_DOWNLOAD_ASSETS = _config.getboolean("ASSET_SOURCE", "auto_download", fallback=True)

ASSETS = {
    "libnvrtc.so.12.1.105": {
        "dest": LIB_DIR,
        "prefix": None,
        "verify_restored_md5": True,
        "expected_md5": "7a6bda9cb8ebca2473fbe9d76d5872a6",
    },
    "libgraphblas.so.8.2.1": {"dest": LIB_DIR, "prefix": None},
    "fcn_resnet50.onnx": {"dest": SHARE_DIR, "prefix": "fcn_resnet50_"},
    "sphereDetection_Mask-RCNN.onnx": {"dest": SHARE_DIR, "prefix": "sphereDetect_"},
    "vlfeat_K80L3.SIFT.tree": {"dest": SHARE_DIR, "prefix": "vlfeat_part_"},
    "libcublasLt.so.12.1.3.1": {"dest": LIB_DIR, "prefix": "libcublasLt.so.12.1.3.1_"},
    "libcublas.so.12.1.3.1": {"dest": LIB_DIR, "prefix": None},
    "libcusolver.so.11.4.5.107": {"dest": LIB_DIR, "prefix": None},
    "libcusparse.so.12.1.0.106": {"dest": LIB_DIR, "prefix": "libcusparse.so.12.1.0.106_"},
}

# Chunk names are fixed because the runtime bundle is versioned and immutable.
REMOTE_CHUNKS = {
    "fcn_resnet50_": ["fcn_resnet50_aa", "fcn_resnet50_ab", "fcn_resnet50_ac"],
    "sphereDetect_": ["sphereDetect_aa", "sphereDetect_ab", "sphereDetect_ac", "sphereDetect_ad"],
    "vlfeat_part_": ["vlfeat_part_aa", "vlfeat_part_ab", "vlfeat_part_ac", "vlfeat_part_ad"],
    "libcublasLt.so.12.1.3.1_": [
        "libcublasLt.so.12.1.3.1_aa",
        "libcublasLt.so.12.1.3.1_ab",
        "libcublasLt.so.12.1.3.1_ac",
        "libcublasLt.so.12.1.3.1_ad",
    ],
    "libcusparse.so.12.1.0.106_": [
        "libcusparse.so.12.1.0.106_aa",
        "libcusparse.so.12.1.0.106_ab",
        "libcusparse.so.12.1.0.106_ac",
    ],
}

SINGLE_FILE_ASSETS = {
    "libnvrtc.so.12.1.105": "libnvrtc.so.12.1.105.xz",
    "libgraphblas.so.8.2.1": "libgraphblas.so.8.2.1.xz",
    "libcublas.so.12.1.3.1": "libcublas.so.12.1.3.1.xz",
    "libcusolver.so.11.4.5.107": "libcusolver.so.11.4.5.107.xz",
}

def _asset_download_url(filename):
    """Build an ownCloud public-share download URL for one asset file."""
    remote_path = f"/assets_compressed/{filename}"
    return f"{ASSET_SOURCE_URL}?{urlencode({'path': remote_path})}"

def _md5(filepath):
    engine = hashlib.md5()
    with open(filepath, "rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            engine.update(block)
    return engine.hexdigest().lower()

def _ensure_checksum(filepath):
    """Ensure that the MD5 pointer for a local file is available."""
    checksum = _md5(filepath)
    pointer = os.path.join(COMPRESSED_DIR, f"{checksum}.md5")
    if os.path.exists(pointer):
        return True

    filename = os.path.basename(filepath)
    temporary = pointer + ".download"
    try:
        _download_to_path(
            _asset_download_url(f"{checksum}.md5"), temporary, 60, f"checksum {checksum}.md5"
        )
        os.replace(temporary, pointer)
        return True
    except Exception as error:
        if os.path.exists(temporary):
            os.remove(temporary)
        logging.error(f"❌ Checksum download failed for {filename}: {error}")
        return False

def _download_file(filename, file_number=None, file_total=None):
    """Download one missing asset and its MD5 pointer from ownCloud."""
    os.makedirs(COMPRESSED_DIR, exist_ok=True)
    destination = os.path.join(COMPRESSED_DIR, filename)
    if os.path.isfile(destination) and os.path.getsize(destination) > 0:
        logging.info(f"⏭️  {filename} already downloaded; skipping download.")
    else:
        temporary = destination + ".download"
        try:
            if file_number is not None and file_total is not None:
                display_name = f"File {file_number}/{file_total} ({file_total - file_number} to go) {filename}"
            else:
                display_name = filename
            _download_to_path(_asset_download_url(filename), temporary, 120, display_name)
            os.replace(temporary, destination)
        except Exception as error:
            if os.path.exists(temporary):
                os.remove(temporary)
            logging.error(f"❌ Asset download failed for {filename}: {error}")
            return False

    return _ensure_checksum(destination)

def _format_bytes(value):
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.1f} {unit}"
        value /= 1024

def _download_to_path(url, destination, timeout, display_name):
    """Download a URL to a temporary path while showing progress."""
    request = Request(url, headers={"User-Agent": "P3-Pipeline/1.0"})
    started = time.time()
    downloaded = 0
    last_logged_percent = -1
    # Match the existing spinner: redraw one live line for each file.
    # Set P3_PROGRESS_LINES=1 when output is redirected to a line-based log.
    line_progress = os.environ.get("P3_PROGRESS_LINES") == "1"
    interactive = not line_progress
    with urlopen(request, timeout=timeout) as response, open(destination, "wb") as output:
        total_header = response.headers.get("Content-Length")
        total = int(total_header) if total_header and total_header.isdigit() else 0
        while True:
            block = response.read(1024 * 1024)
            if not block:
                break
            output.write(block)
            downloaded += len(block)
            elapsed = max(time.time() - started, 0.001)
            speed = downloaded / elapsed
            if total:
                percent = min(100.0, downloaded * 100.0 / total)
                width = 30
                filled = int(width * percent / 100)
                bar = "#" * filled + "-" * (width - filled)
                status = f"[{bar}] {percent:6.2f}%"
                size = f"{_format_bytes(downloaded)}/{_format_bytes(total)}"
            else:
                status = "[progress]"
                size = _format_bytes(downloaded)
            message = f"   ⬇️  {display_name}: {status} {size} at {_format_bytes(speed)}/s"
            if interactive:
                # Clear the current line before redrawing the progress bar.
                sys.stdout.write(f"\r\033[2K{message}")
                sys.stdout.flush()
            elif total and line_progress:
                # Optional readable progress without carriage-return redraws.
                logged_percent = int(percent // 5) * 5
                if logged_percent != last_logged_percent or percent >= 100:
                    print(message)
                    last_logged_percent = logged_percent
    if interactive:
        sys.stdout.write("\n")
        sys.stdout.flush()
    elif downloaded:
        # Exactly one completed progress line per file in line/log mode.
        if total:
            percent = min(100.0, downloaded * 100.0 / total)
            width = 30
            filled = int(width * percent / 100)
            bar = "#" * filled + "-" * (width - filled)
            status = f"[{bar}] {percent:6.2f}%"
            size = f"{_format_bytes(downloaded)}/{_format_bytes(total)}"
        else:
            status = "[complete]"
            size = _format_bytes(downloaded)
        elapsed = max(time.time() - started, 0.001)
        print(f"   ✅ {display_name}: {status} {size} at {_format_bytes(downloaded / elapsed)}/s")

def ensure_compressed_assets():
    """Download missing compressed assets before the restoration phase."""
    if not AUTO_DOWNLOAD_ASSETS:
        return True

    pending = set(asset_cache.pending_assets(ASSETS))
    if not pending:
        logging.info("✅ All runtime assets are already restored; skipping archive checks.")
        return True

    required = []
    seen = set()

    def add_required(filename):
        if filename not in seen:
            seen.add(filename)
            required.append(filename)

    for name, config in ASSETS.items():
        if name not in pending:
            continue
        if config["prefix"]:
            for filename in REMOTE_CHUNKS.get(config["prefix"], []):
                add_required(filename)
        else:
            add_required(SINGLE_FILE_ASSETS[name])

    total_files = len(required)
    return all(
        _download_file(filename, file_number, total_files)
        for file_number, filename in enumerate(required, start=1)
    )

def _run_with_spinner(msg, func, *args, **kwargs):
    done = False
    def _spin():
        for c in itertools.cycle(r'\|/-'):
            if done:
                break
            sys.stdout.write(f'\r   ⏳ {msg} {c}')
            sys.stdout.flush()
            time.sleep(0.1)
    t = threading.Thread(target=_spin, daemon=True)
    t.start()
    try:
        return func(*args, **kwargs)
    finally:
        done = True
        sys.stdout.write(f'\r   ✅ {msg} done.\n')
        sys.stdout.flush()

def verify_md5(filepath):
    """Gebruikt de md5sum module voor pointer-verificatie."""
    return md5sum.verify(filepath)

def restore_asset(name, config):
    target_path = os.path.join(config["dest"], name)
    if os.path.exists(target_path):
        logging.info(f"✔️  {name} is already present.")
        return True

    logging.info(f"🔍 Restoring asset: {name}...")
    temp_xz = os.path.join(COMPRESSED_DIR, f"{name}.xz")

    if config["prefix"]:
        logging.info(f"   🧩 Merging chunks...")
        try:
            chunks = sorted([
                f for f in os.listdir(COMPRESSED_DIR) 
                if f.startswith(config["prefix"]) and not f.endswith(".md5")
            ])
            
            if not chunks:
                logging.error(f"   ❌ No chunks found for prefix: {config['prefix']}")
                return False
            
            # Verifieer elke chunk met de md5sum module
            for chunk in chunks:
                chunk_path = os.path.join(COMPRESSED_DIR, chunk)
                logging.info(f"   🔒 Verifying chunk: {chunk}")
                if not md5sum.verify(chunk_path):
                    logging.error(f"   ❌ MD5 verification failed for chunk: {chunk}")
                    return False

            # Voeg chunks samen tot een tijdelijk .xz bestand
            def _merge():
                with open(temp_xz, "wb") as outfile:
                    for chunk in chunks:
                        chunk_path = os.path.join(COMPRESSED_DIR, chunk)
                        with open(chunk_path, "rb") as infile:
                            shutil.copyfileobj(infile, outfile)
            _run_with_spinner(f"Merging chunks for {name}", _merge)
            if not _ensure_checksum(temp_xz):
                return False
        except Exception as e:
            logging.error(f"   ❌ Error while merging chunks for {name}: {e}")
            return False

    if os.path.exists(temp_xz):
        # Verifieer het (samengevoegde) .xz bestand
        if not md5sum.verify(temp_xz):
            logging.error(f"   ❌ MD5 verification failed for archive: {name}.xz")
            if config["prefix"]: os.remove(temp_xz)
            return False

        logging.info(f"   📂 Decompressing via xz module...")
        try:
            # Use the xz module for native decompression
            if _run_with_spinner(f"Decompressing {name}", xz.decompress, temp_xz, target_path):
                expected_md5 = config.get("expected_md5")
                if config.get("verify_restored_md5"):
                    restored_md5 = _md5(target_path)
                    valid_md5 = (
                        restored_md5 == expected_md5
                        if expected_md5
                        else md5sum.verify(target_path)
                    )
                    if not valid_md5:
                        logging.error(
                            f"   ❌ MD5 verification failed for restored library: {name} "
                            f"(got {restored_md5}, expected {expected_md5})"
                        )
                        if os.path.exists(target_path):
                            os.remove(target_path)
                        return False
                if config["prefix"] and os.path.exists(temp_xz):
                    os.remove(temp_xz)
                logging.info(f"   ✅ {name} restored successfully.")
                return True
            else:
                logging.error(f"   ❌ Decompression failed for {name}")
                return False
        except Exception as e:
            logging.error(f"   ❌ Error during restoration of {name}: {e}")
            return False
            
    return False

def setup_environment():
    logging.info("🔗 Configuring symlinks in lib/...")
    links = {
        "libgraphblas.so": "libgraphblas.so.8.2.1",
        "libgraphblas.so.8": "libgraphblas.so.8.2.1",
        "libcublasLt.so.12": "libcublasLt.so.12.1.3.1",
        "libcublas.so.12": "libcublas.so.12.1.3.1",
        "libcusolver.so.11": "libcusolver.so.11.4.5.107",
        "libcusparse.so.12": "libcusparse.so.12.1.0.106",
        "libcudart.so.12": "libcudart.so.12.1.105",
        "libnvJitLink.so.12": "libnvJitLink.so.12.1.105",
        "libnvrtc.so.12": "libnvrtc.so.12.1.105",
        "libnvToolsExt.so.1": "libnvToolsExt.so.1.0.0",
    }
    try:
        current_dir = os.getcwd()
        if not os.path.exists(LIB_DIR):
            os.makedirs(LIB_DIR)
            
        os.chdir(LIB_DIR)
        for link, target in links.items():
            if not os.path.lexists(link) and os.path.exists(target):
                if os.name == 'nt':
                    try:
                        os.symlink(target, link)
                    except:
                        shutil.copy2(target, link)
                else:
                    os.symlink(target, link)
                logging.info(f"   ✅ {link} -> {target}")
        os.chdir(current_dir)
    except Exception as e:
        logging.warning(f"⚠️  Symlink setup limited: {e}")

def resolve_lib_symlinks():
    if os.name != 'nt':
        return
    lib_path = Path(LIB_DIR).resolve()
    if not lib_path.drive:
        lib_path = Path(os.path.splitdrive(os.getcwd())[0] + str(lib_path))
    wsl_lib = f"/mnt/{lib_path.drive[0].lower()}/{lib_path.as_posix()[3:]}"
    subprocess.run(["wsl", "-e", "sh", "-c",
        f"cd '{wsl_lib}' && "
        f"for f in *.so*; do "
        f"  [ -L \"$f\" ] && cp -f \"$(readlink \"$f\")\" \"$f\" 2>/dev/null; "
        f"done"
    ])
    logging.info("🔁 AliceVision library symlinks resolved")

def main():
    print("="*60)
    print("🌟 P3 Personal Photogrammatry Pipeline Launcher 🌟")
    print("="*60)

    # Prepare the environment for the subprocess
    new_env = os.environ.copy()

    # Forceer het juiste platform om 'xcb' fouten op Windows te voorkomen
    if os.name == 'nt':
        new_env["QT_QPA_PLATFORM"] = "windows"
        logging.info("🖥️  Windows environment: forcing QT_QPA_PLATFORM to 'windows'")
    else:
        new_env["QT_QPA_PLATFORM"] = "xcb"
        logging.info("🐧 Linux environment: forcing QT_QPA_PLATFORM to 'xcb'")

    for d in [LIB_DIR, SHARE_DIR]:
        os.makedirs(d, exist_ok=True)

    if not ensure_compressed_assets():
        print("\n❌ Required assets could not be downloaded.")
        sys.exit(1)

    success = True
    for name, config in ASSETS.items():
        if not restore_asset(name, config):
            success = False

    if not success:
        print("\n❌ Asset restoration failed.")
        sys.exit(1)

    setup_environment()
    resolve_lib_symlinks()

    print("\n🚀 Starting application...")
    main_script = os.path.join(BASE_DIR, "main.py")
    
    try:
        # Start main.py met de geforceerde omgeving
        subprocess.run([sys.executable, main_script], env=new_env, cwd=BASE_DIR)
    except KeyboardInterrupt:
        print("\n👋 Launcher closed.")
    except Exception as e:
        print(f"\n❌ Critical error while starting main.py: {e}")

if __name__ == "__main__":
    main()
