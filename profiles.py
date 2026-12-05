import os
import json
from core import PathManager, generate_serpro_tag

# PathManager instantie
_path_manager = PathManager()
PROFILE_DIR = _path_manager.profiles_dir

def ensure_profile_dir():
    """Zorgt dat de globale profiles map bestaat."""
    _path_manager.ensure_profiles_dir()

def load_all_profiles():
    """Scant de globale map en laadt alle JSON profielen in een dictionary."""
    ensure_profile_dir()
    all_profiles = {}
    files = sorted([f for f in os.listdir(PROFILE_DIR) if f.endswith(".json")])
    
    if "default.json" in files:
        files.insert(0, files.pop(files.index("default.json")))
    
    for filename in files:
        path = os.path.join(PROFILE_DIR, filename)
        try:
            with open(path, 'r') as f:
                data = json.load(f)
                name = data.get("name", filename.replace(".json", ""))
                all_profiles[name] = data
        except Exception:
            pass
    return all_profiles

def save_global_profile(name, settings):
    """Slaat een profiel op in de globale profiles map (profiles/)."""
    ensure_profile_dir()
    path = _path_manager.get_profile_path(name)
    with open(path, 'w') as f:
        json.dump({"name": name, "settings": settings}, f, indent=4)
    return path

def save_project_snapshot(proj_name, settings, base_dir=None, vertex_count=None):
    """Slaat een snapshot op in de projectmap (projects/<naam>/profile.<naam>.json)."""
    if base_dir is None:
        base_dir = os.path.dirname(os.path.abspath(__file__))
    pm = PathManager(base_dir)
    pm.ensure_project_dir(proj_name)
    
    path = pm.get_project_snapshot_path(proj_name)
    
    data = {
        "project": proj_name,
        "type": "execution_snapshot",
        "serpro": generate_serpro_tag(settings, vertex_count),
        "settings": settings
    }
    
    with open(path, 'w') as f:
        json.dump(data, f, indent=4)
    return path
