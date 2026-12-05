import hashlib
import os

def verify(filepath):
    """Berekent hash en checkt of er een [hash].md5 bestand bestaat."""
    try:
        md5_engine = hashlib.md5()
        with open(filepath, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                md5_engine.update(byte_block)
        actual_hash = md5_engine.hexdigest().lower()
        
        # De pointer-logica: zoek naar het bestand met de hash als naam
        directory = os.path.dirname(filepath)
        pointer_file = os.path.join(directory, f"{actual_hash}.md5")
        
        if os.path.exists(pointer_file):
            return True
        return False
    except Exception:
        return False