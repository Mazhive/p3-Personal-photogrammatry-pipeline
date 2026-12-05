"""Fast checks for already-restored runtime assets.

This module deliberately checks the restored runtime files first.  A second
launcher run can therefore skip archive checksum scans, downloads and
decompression when the runtime is already complete.
"""

import os


def restored_path(name, config):
    """Return the expected path of a restored runtime asset."""
    return os.path.join(config["dest"], name)


def is_restored(name, config):
    """Return True when a restored asset exists and is not empty."""
    path = restored_path(name, config)
    return os.path.isfile(path) and os.path.getsize(path) > 0


def pending_assets(assets):
    """Return asset names that still need restoring."""
    return [name for name, config in assets.items() if not is_restored(name, config)]


def all_restored(assets):
    """Return True when every configured runtime asset is already restored."""
    return not pending_assets(assets)
