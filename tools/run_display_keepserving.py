"""Display r3 replay: keep serving until the brief's measured stop criteria."""
import json
import os
from pathlib import Path
import time


class StopPolicy:
    def __init__(self, started):
        self.started = started
        self.migration = None
        self.last_activity = started
        self.restart = None

    def activity(self, now, migration=False):
        self.last_activity = now
        if migration and self.migration is None:
            self.migration = now

    def reason(self, now):
        if self.migration is not None and now - max(self.migration, self.last_activity) >= 2700:
            return '45-minutes-without-springboard-activity-after-migration'
        if self.migration is None and self.restart is not None and now - self.restart >= 4500:
            return '75-minutes-after-lsd-restart-without-migration'
        if now - self.started >= 12600:
            return '3.5-hours-total'
        return None


def observe(root, prefix):
    from tools import measure_display_render_present as display
    root, prefix = Path(root), Path(prefix)
    policy = StopPolicy(time.monotonic())
    lines = display.PassiveLines(root / 'ui-logs/com.apple.SpringBoard.stderr.log')
    backboard_events = display.EventReader(root / 'application-followup/observe-backboardd/stdout')
    events = display.EventReader(root / 'application-followup/observe-springboard/stdout')
    seen, lsd = set(), set()
    (root / 'observer-ready').touch()
    census_at = -10
    while not (root / 'observer-stop').exists():
        now = time.monotonic()
        for line in lines.read():
            if os.environ.get('XSIM_DISPLAY_DATA_SNAPSHOTS') == '1' and b'FBSServiceMilestoneDataMigrationCompleted' in line and policy.migration is None:
                from tools.display_data_snapshots import snapshot
                snapshot(root, 'migration-complete')
            policy.activity(now, b'FBSServiceMilestoneDataMigrationCompleted' in line)
        fault = None
        for event in backboard_events.read():
            if event.get('kind') == 'fault_delivery':
                fault = 'backboardd-exited'
        for event in events.read():
            if event.get('kind') == 'fault_delivery':
                fault = 'springboard-fault'
            policy.activity(now, event.get('kind') == 'migration_reply')
            with (root / 'springboard-events.jsonl').open('a') as stream:
                stream.write(json.dumps(dict(unix=time.time(), event=event)) + '\n')
        reason = fault
        if now - census_at >= 10:
            display.passive_identities(root, seen)
            census_at = now
            reason = reason or display.passive_exit_reason(root)
            for receipt in root.glob('original-*.json'):
                row = json.loads(receipt.read_text())
                if any(p.endswith('/usr/libexec/lsd') for p in row['images']):
                    lsd.add((row['pid'], row['start_ticks']))
                if any(p.endswith('/usr/libexec/backboardd') for p in row['images']):
                    try:
                        fields = Path('/proc', str(row['pid']), 'stat').read_text().rsplit(')', 1)[1].split()
                        if fields[0] == 'Z' or fields[19] != row['start_ticks']:
                            reason = reason or 'backboardd-exited'
                    except FileNotFoundError:
                        reason = reason or 'backboardd-exited'
            if len(lsd) >= 2 and policy.restart is None:
                policy.restart = now
        reason = reason or policy.reason(now)
        display.save(root / 'passive-progress.json', dict(
            elapsed_seconds=now-policy.started, unix_time=time.time(), reason=reason,
            migration_seconds=None if policy.migration is None else policy.migration-policy.started,
            last_activity_seconds=policy.last_activity-policy.started,
            lsd_restart_seconds=None if policy.restart is None else policy.restart-policy.started))
        if reason:
            (root / 'finish').touch()
            return
        for _ in range(20):
            if (root / 'observer-stop').exists():
                break
            time.sleep(0.05)


if __name__ == '__main__':
    from tools.run_display_savedreply import main
    base = Path('/mnt/DATA/xsim-linux-cache')
    os.environ['XSIM_DISPLAY_KEEP_SERVING'] = '1'
    os.environ['XSIM_DISPLAY_HOST_PROVIDER'] = str(base / 'display-sfb-lookup-20261109-r2/provider')
    raise SystemExit(main(base / 'display-springboard-keepserving-20261109-r3', base / 'display-lookup-r2-prefix'))
