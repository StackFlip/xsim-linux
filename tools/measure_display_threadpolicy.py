"""Follow SpringBoard policy continuation with persistent backboard commit sites."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import measure_display_sqlite_mincore as prior
from tools import measure_display_render_present as display

base_render = display.observer.render


def configuration(process, role):
    cfg = prior.configuration(process, role)
    if role == 'backboardd':
        # Keep the authenticated post-dispatch site installed across worker exits.
        # No saved thread object or rotating return breakpoint is needed here.
        site = cfg['stages']['commit_receive']
        site.pop('static_add', None)
        site['once'] = False
        cfg['initial'] = ['commit_receive']
        cfg['stages'] = {'commit_receive': site}
        cfg['profile_threads'] = False
    return cfg


def render(config, source_root=None):
    script = base_render(config, source_root)
    needle = '            profile_sample()'
    assert script.count(needle) == 1
    return script.replace(needle,
        "            if CONFIG.get('profile_threads', True): profile_sample()")


if __name__ == '__main__':
    display.configuration = configuration
    display.observer.render = render
    display.observe()
