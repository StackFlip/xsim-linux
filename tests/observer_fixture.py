"""Select the owner container for synthetic debugger qualification."""
import os
import shutil


def observer_prefix(default_container='xsim-bootstrap', environment=None):
    """An explicit owner wins over host GDB; otherwise retain the local fallback."""
    container = os.environ.get('XSIM_OBSERVER_TEST_CONTAINER')
    if not container and shutil.which('gdb'):
        return []
    prefix = ['docker', 'exec', '--user', 'root']
    for key, value in (environment or {}).items():
        prefix += ['--env', key + '=' + value]
    return prefix + [container or default_container]
