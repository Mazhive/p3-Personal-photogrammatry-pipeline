import os
import sys

# De absolute basis-map van je applicatie/bundle
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))

def get_bundle_path(*args):
    """Berekent een pad relatief aan de root van de bundle."""
    return os.path.join(ROOT_DIR, *args)

# Gedefinieerde mappen binnen de bundle
AV_BIN = get_bundle_path("alicevision_bin")
AV_LIB = get_bundle_path("lib")
AV_SHARE = get_bundle_path("share", "aliceVision")
OCIO_CONFIG = os.path.join(AV_SHARE, "config.ocio")
MVS_BIN = get_bundle_path("openmvs_bin")