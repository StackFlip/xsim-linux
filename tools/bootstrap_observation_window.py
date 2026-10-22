"""Finite replay deadlines that preserve the transition after data migration.

Times use one monotonic clock, supplied by the caller. A completed migration
never falls back to the shorter startup deadline. Viewer and fixture lifetimes
are separate limits and must include the cleanup reserve.
"""
from dataclasses import dataclass, field


@dataclass
class ObservationWindow:
    registered_at: float
    startup_seconds: float = 600
    migration_seconds: float = 2100
    migration_extension_seconds: float = 300
    migration_progress_grace: float = 120
    after_migration_seconds: float = 180
    after_clean_trap_seconds: float = 360
    after_getters_seconds: float = 25
    migration_seen: bool = False
    migration_completed_at: float | None = None
    last_migration_progress_at: float | None = None
    clean_trap_at: float | None = None
    getters_completed_at: float | None = None
    extension_used: bool = False
    changes: list = field(default_factory=list)

    def migration_progress(self, now):
        self.migration_seen = True
        self.last_migration_progress_at = now

    def migration_completed(self, now):
        self.migration_progress(now)
        if self.migration_completed_at is None:
            self.migration_completed_at = now
            self.changes.append(dict(event='migration-completed', at=now,
                                     observe_until=now + self.after_migration_seconds))

    def clean_trap(self, now):
        if self.clean_trap_at is None:
            self.clean_trap_at = now

    def getters_completed(self, now):
        if self.getters_completed_at is None:
            self.getters_completed_at = now

    def deadline(self, now):
        if self.getters_completed_at is not None:
            return self.getters_completed_at + self.after_getters_seconds
        if self.clean_trap_at is not None:
            return self.clean_trap_at + self.after_clean_trap_seconds
        if self.migration_completed_at is not None:
            return self.migration_completed_at + self.after_migration_seconds
        if not self.migration_seen:
            return self.registered_at + self.startup_seconds
        limit = self.registered_at + self.migration_seconds
        if (not self.extension_used and now >= limit - self.migration_progress_grace
                and self.last_migration_progress_at is not None
                and now - self.last_migration_progress_at <= self.migration_progress_grace):
            self.extension_used = True
            self.changes.append(dict(event='migration-progress-extension', at=now,
                                     last_progress=self.last_migration_progress_at,
                                     observe_until=limit + self.migration_extension_seconds))
        return limit + (self.migration_extension_seconds if self.extension_used else 0)

    def expired(self, now):
        return now >= self.deadline(now)
