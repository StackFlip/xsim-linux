"""Explicit command, path and wait-status contract for synthetic observers."""
import os
from pathlib import Path
import resource
import shutil

ROOT = Path(__file__).resolve().parents[1]


def disable_fixture_core_reports():
    """Keep natural signal exits without launching Linux's piped core handler.

    Zero disables ordinary core files but not a core_pattern pipe. Linux uses
    the one-byte limit to suppress that pipe as well. Ptrace remains enabled.
    """
    resource.setrlimit(resource.RLIMIT_CORE, (1, 1))


def uses_container():
    return bool(os.environ.get('XSIM_OBSERVER_TEST_CONTAINER') or not shutil.which('gdb'))


def observer_path(relative):
    return str((Path('/workspace') if uses_container() else ROOT) / relative)


def signal_status(signum):
    return 128 + signum if uses_container() else -signum


def observer_prefix(default_container='xsim-bootstrap', environment=None):
    """Carry configuration and GDB imports through either execution backend."""
    root = Path('/workspace') if uses_container() else ROOT
    imports = os.pathsep.join([str(root), str(root / 'tests'), os.environ.get('PYTHONPATH', '')])
    settings = {'PYTHONPATH': imports, **(environment or {})}
    if not uses_container():
        return ['env', *[key + '=' + value for key, value in settings.items()]]
    prefix = ['docker', 'exec', '--user', 'root']
    for key, value in settings.items():
        prefix += ['--env', key + '=' + value]
    return prefix + [os.environ.get('XSIM_OBSERVER_TEST_CONTAINER') or default_container]
