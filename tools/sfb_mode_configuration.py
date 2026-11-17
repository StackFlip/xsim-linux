"""Use explicit Apple-profile geometry and a measured Qt output refresh rate."""
import hashlib
import json
import math
import os
from pathlib import Path
import plistlib


def load_mode_configuration(path):
    mode = json.loads(Path(path).read_text())
    profile = Path(mode['device_profile'])
    cache = Path('/mnt/DATA/xsim-linux-cache')
    if os.environ.get('XSIM_FILESYSTEM_ROOT') and profile.is_relative_to(cache):
        profile = Path(os.environ['XSIM_FILESYSTEM_ROOT']) / profile.relative_to(cache)
    profile_bytes = profile.read_bytes()
    if hashlib.sha256(profile_bytes).hexdigest() != mode['device_profile_sha256']:
        raise ValueError('Selected original device profile hash changed')
    profile = plistlib.loads(profile_bytes)
    for field, original in [('width', 'mainScreenWidth'), ('height', 'mainScreenHeight'),
                            ('preferred_ui_scale', 'mainScreenScale'), ('model_identifier', 'modelIdentifier')]:
        if mode[field] != profile[original]:
            raise ValueError('Display mode disagrees with selected original profile: ' + field)
    if mode.get('refresh_available') is not True or mode.get('refresh_source') != 'QScreen::refreshRate':
        raise ValueError('Display mode needs an actual Qt output refresh measurement')
    refresh = mode['refresh_centihz']
    if type(refresh) is not int or not 3000 <= refresh <= 100000:
        raise ValueError('Measured refresh must be an integer in centihertz')
    if not math.isfinite(mode['refresh_hz']) or abs(mode['refresh_hz'] * 100 - refresh) > .5:
        raise ValueError('Centihertz disagrees with measured Qt refresh')
    for field in ('width', 'height', 'preferred_ui_scale'):
        if mode[field] <= 0 or int(mode[field]) != mode[field]:
            raise ValueError('Display mode must be a positive integer: ' + field)
    return mode


def mode_arguments(mode):
    return ['--width', str(int(mode['width'])), '--height', str(int(mode['height'])),
            '--scale', str(int(mode['preferred_ui_scale'])),
            '--refresh-centihz', str(mode['refresh_centihz'])]
