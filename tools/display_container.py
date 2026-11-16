"""Select an explicit private display container while preserving the default."""
import os


def container_name():
    name = os.environ.get('XSIM_DISPLAY_CONTAINER', 'xsim-display')
    if name != 'xsim-display' and not name.startswith(('xsim-clean-', 'xsim-rebase-')):
        raise ValueError('display container must be xsim-display or xsim-clean-* or xsim-rebase-*')
    return name
