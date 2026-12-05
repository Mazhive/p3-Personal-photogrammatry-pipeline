# FILE: core.py
import os
import psutil
from typing import Dict, Any

# ---------------------------------------------------------
# 1. SETTINGS SCHEMA (Central contract for keys and SerPro codes)
# ---------------------------------------------------------
# Key Constants (single source of truth voor sleutelnamen)
K_PINHOLE = "pinhole"
K_THREADS = "threads"
K_DENSIFY_RES = "densify_res"
K_REMOVE_SPURS = "remove_spurs"
K_CLOSE_HOLE = "close_hole"
K_DECIMATE_RECON = "decimate_recon"
K_ROI_ENABLED = "roi_enabled"
K_ROI_VALUE = "roi_value"
K_FUSION_VIEWS = "fusion_views"
K_REFINE_STEPS = "refine_steps"
K_REFINE_SCALE = "refine_scale"
K_DECIMATE_FINAL = "decimate_final"

SETTINGS_SCHEMA = {
    K_PINHOLE: {
        "serpro_base": "PIN",
        "serpro_neg": "POFF",
        "default": True,
        "type": "bool"
    },
    K_THREADS: {
        "serpro_code": "TH",
        "default": None,
        "type": "int"
    },
    K_DENSIFY_RES: {
        "serpro_code": "DRE",
        "default": 2,
        "type": "int",
        "min": 0,
        "max": 3
    },
    K_REMOVE_SPURS: {
        "serpro_code": "RSP",
        "default": 1,
        "type": "int",
        "min": 0,
        "max": 10
    },
    K_CLOSE_HOLE: {
        "serpro_code": "CHO",
        "default": 20,
        "type": "int",
        "min": 0,
        "max": 100
    },
    K_DECIMATE_RECON: {
        "serpro_code": "DCR",
        "default": 70,
        "type": "int",
        "min": 1,
        "max": 100
    },
    K_ROI_ENABLED: {
        "serpro_base": "RON",
        "serpro_neg": "ROF",
        "default": True,
        "type": "bool"
    },
    K_ROI_VALUE: {
        "serpro_code": "ROV",
        "default": 6,
        "type": "int",
        "min": 0,
        "max": 10
    },
    K_FUSION_VIEWS: {
        "serpro_code": "FUV",
        "default": 3,
        "type": "int",
        "min": 2,
        "max": 12
    },
    K_REFINE_STEPS: {
        "serpro_base": "RSON",
        "serpro_neg": "RSOFF",
        "default": True,
        "type": "bool"
    },
    K_REFINE_SCALE: {
        "serpro_code": "RSC",
        "default": 1,
        "type": "int",
        "min": 1,
        "max": 3
    },
    K_DECIMATE_FINAL: {
        "serpro_code": "DFI",
        "default": 50,
        "type": "int",
        "min": 1,
        "max": 100
    }
}

# ---------------------------------------------------------
# 2. PATH MANAGER
# ---------------------------------------------------------
class PathManager:
    def __init__(self, base_dir: str = None):
        if base_dir is None:
            base_dir = os.path.dirname(os.path.abspath(__file__))
        self.base_dir = base_dir

    @property
    def profiles_dir(self) -> str:
        return os.path.join(self.base_dir, "profiles")

    @property
    def projects_dir(self) -> str:
        return os.path.join(self.base_dir, "projects")

    def get_project_path(self, project_name: str) -> str:
        return os.path.join(self.projects_dir, project_name)

    def get_profile_path(self, profile_name: str) -> str:
        filename = f"{profile_name.replace(' ', '_').lower()}.json"
        return os.path.join(self.profiles_dir, filename)

    def get_project_snapshot_path(self, project_name: str) -> str:
        return os.path.join(self.get_project_path(project_name), f"profile.{project_name}.json")

    def ensure_profiles_dir(self):
        os.makedirs(self.profiles_dir, exist_ok=True)

    def ensure_projects_dir(self):
        os.makedirs(self.projects_dir, exist_ok=True)

    def ensure_project_dir(self, project_name: str):
        os.makedirs(self.get_project_path(project_name), exist_ok=True)

# ---------------------------------------------------------
# 3. SYSTEM MONITOR
# ---------------------------------------------------------
def get_system_stats() -> Dict[str, Any]:
    return {
        "cpu_percent": psutil.cpu_percent(interval=0.1),
        "ram": psutil.virtual_memory(),
        "swap": psutil.swap_memory()
    }

def is_under_memory_pressure(ram_threshold: int = 90, swap_threshold: int = 50) -> bool:
    stats = get_system_stats()
    return (stats["ram"].percent > ram_threshold) or (stats["swap"].percent > swap_threshold)

def get_cpu_count(logical: bool = True) -> int:
    return psutil.cpu_count(logical=logical)

def get_recommended_threads(percentage: float = 0.85) -> int:
    total = get_cpu_count()
    return max(1, round(total * percentage))

# ---------------------------------------------------------
# 4. SERPRO ENGINE
# ---------------------------------------------------------
def generate_serpro_tag(settings: Dict[str, Any], vertex_count: int = None) -> str:
    pin = (
        SETTINGS_SCHEMA[K_PINHOLE]["serpro_base"]
        if settings.get(K_PINHOLE, True)
        else SETTINGS_SCHEMA[K_PINHOLE]["serpro_neg"]
    )
    th = f"{SETTINGS_SCHEMA[K_THREADS]['serpro_code']}{settings.get(K_THREADS, '?')}"
    dre = f"{SETTINGS_SCHEMA[K_DENSIFY_RES]['serpro_code']}{settings.get(K_DENSIFY_RES, '?')}"
    rsp = f"{SETTINGS_SCHEMA[K_REMOVE_SPURS]['serpro_code']}{settings.get(K_REMOVE_SPURS, '?')}"
    cho = f"{SETTINGS_SCHEMA[K_CLOSE_HOLE]['serpro_code']}{settings.get(K_CLOSE_HOLE, '?')}"
    dcr = f"{SETTINGS_SCHEMA[K_DECIMATE_RECON]['serpro_code']}{settings.get(K_DECIMATE_RECON, '?')}"
    
    roi_val = settings.get(K_ROI_VALUE, 6)
    roi_status = (
        SETTINGS_SCHEMA[K_ROI_ENABLED]["serpro_base"]
        if settings.get(K_ROI_ENABLED, True)
        else SETTINGS_SCHEMA[K_ROI_ENABLED]["serpro_neg"]
    )
    ron = f"{roi_status}{roi_val}"
    
    fuv = f"{SETTINGS_SCHEMA[K_FUSION_VIEWS]['serpro_code']}{settings.get(K_FUSION_VIEWS, '?')}"
    rs = (
        SETTINGS_SCHEMA[K_REFINE_STEPS]["serpro_base"]
        if settings.get(K_REFINE_STEPS, False)
        else SETTINGS_SCHEMA[K_REFINE_STEPS]["serpro_neg"]
    )
    rsc = f"{SETTINGS_SCHEMA[K_REFINE_SCALE]['serpro_code']}{settings.get(K_REFINE_SCALE, '?')}"
    dfi = f"{SETTINGS_SCHEMA[K_DECIMATE_FINAL]['serpro_code']}{settings.get(K_DECIMATE_FINAL, '?')}"
    
    serpro = f"{pin}.{th}.{dre}.{rsp}.{cho}.{dcr}.{ron}.{fuv}.{rs}.{rsc}.{dfi}"
    if vertex_count is not None:
        from utils import format_vertex_count
        serpro += f".{format_vertex_count(vertex_count)}"
    return serpro

def get_default_settings() -> Dict[str, Any]:
    """Returns a dictionary with all default settings from SETTINGS_SCHEMA."""
    defaults = {}
    for key, schema in SETTINGS_SCHEMA.items():
        if "default" in schema:
            defaults[key] = schema["default"]
    return defaults

def get_settings_for_ui() -> Dict[str, Any]:
    """Returns settings with UI-friendly structure including min/max for sliders."""
    ui_settings = {}
    for key, schema in SETTINGS_SCHEMA.items():
        ui_settings[key] = {
            "default": schema.get("default"),
            "type": schema.get("type"),
            "min": schema.get("min"),
            "max": schema.get("max"),
            "serpro_code": schema.get("serpro_code") or schema.get("serpro_base", "")
        }
    return ui_settings
