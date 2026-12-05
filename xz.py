import lzma
import shutil

def decompress(source_xz, dest_path):
    """Pakt .xz uit naar doellocatie."""
    try:
        with lzma.open(source_xz) as f_in:
            with open(dest_path, 'wb') as f_out:
                shutil.copyfileobj(f_in, f_out)
        return True
    except Exception:
        return False