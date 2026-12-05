"""Unit tests for native/workloop_sync_ipc_linux_v68.cpp."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class WorkloopSyncIpcV68Tests(unittest.TestCase):
    def test_priority_policy_and_setpriority_branches(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / ".cache/large") as tmp:
            tmp_path = Path(tmp)
            inc_dir = tmp_path / "include" / "darlingserver"
            inc_dir.mkdir(parents=True)
            (inc_dir / "thread.hpp").write_text(
                """#pragma once
namespace DarlingServer {
class Thread {
    int _id;
    bool _dead;
public:
    Thread(int id, bool dead = false) : _id(id), _dead(dead) {}
    int id() const { return _id; }
    bool isDead() const { return _dead; }
};
}
""",
                encoding="utf-8",
            )
            mocks_c = tmp_path / "mocks.c"
            mocks_c.write_text(
                """int mock_owner_policy = 0;
int mock_donor_policy = 0;
int mock_owner_getprio_errno = 0;
int mock_donor_getprio_errno = 0;
int mock_owner_nice = 0;
int mock_donor_nice = 0;
int mock_setprio_rc = 0;
int mock_setprio_errno = 0;
int mock_setprio_calls = 0;
int mock_setprio_last_which = -1;
unsigned int mock_setprio_last_who = 0;
int mock_setprio_last_nice = 999;

int *__errno_location(void);

int sched_getscheduler(int pid) {
    if (pid == 101) return mock_owner_policy;
    if (pid == 202) return mock_donor_policy;
    return -1;
}

int getpriority(int which, unsigned int who) {
    (void)which;
    if (who == 101) {
        *__errno_location() = mock_owner_getprio_errno;
        return mock_owner_nice;
    }
    if (who == 202) {
        *__errno_location() = mock_donor_getprio_errno;
        return mock_donor_nice;
    }
    *__errno_location() = 3;
    return -1;
}

int setpriority(int which, unsigned int who, int prio) {
    ++mock_setprio_calls;
    mock_setprio_last_which = which;
    mock_setprio_last_who = who;
    mock_setprio_last_nice = prio;
    if (mock_setprio_rc != 0) {
        *__errno_location() = mock_setprio_errno;
        return mock_setprio_rc;
    }
    if (who == 101) {
        mock_owner_nice = prio;
    }
    return 0;
}
""",
                encoding="utf-8",
            )
            harness_cpp = tmp_path / "harness.cpp"
            harness_cpp.write_text(
                """#include <darlingserver/thread.hpp>
#include <cerrno>
#include <cstdio>
#include <sched.h>
#include <sys/resource.h>

extern "C" {
int dtape_sync_ipc_linux_priority(void *context, int *tid, int *priority);
int dtape_sync_ipc_linux_check(void *owner_context, void *donor_context, int values[4]);
int dtape_sync_ipc_linux_policy(void *owner_context, void *donor_context);

extern int mock_owner_policy;
extern int mock_donor_policy;
extern int mock_owner_getprio_errno;
extern int mock_donor_getprio_errno;
extern int mock_owner_nice;
extern int mock_donor_nice;
extern int mock_setprio_rc;
extern int mock_setprio_errno;
extern int mock_setprio_calls;
extern int mock_setprio_last_which;
extern unsigned int mock_setprio_last_who;
extern int mock_setprio_last_nice;
}

static void reset_mocks() {
    mock_owner_policy = SCHED_OTHER;
    mock_donor_policy = SCHED_OTHER;
    mock_owner_getprio_errno = 0;
    mock_donor_getprio_errno = 0;
    mock_owner_nice = 0;
    mock_donor_nice = 0;
    mock_setprio_rc = 0;
    mock_setprio_errno = 0;
    mock_setprio_calls = 0;
    mock_setprio_last_which = -1;
    mock_setprio_last_who = 0;
    mock_setprio_last_nice = 999;
}

#define CHECK(cond) do { if (!(cond)) { std::fprintf(stderr, "FAIL line %d: %s\\n", __LINE__, #cond); return __LINE__; } } while (0)

int main() {
    DarlingServer::Thread owner(101);
    DarlingServer::Thread donor(202);
    DarlingServer::Thread dead_owner(101, true);

    /* 1. Null donor succeeds without setpriority. */
    reset_mocks();
    {
        int values[4] = {-1, -1, -1, -1};
        CHECK(dtape_sync_ipc_linux_check(&owner, nullptr, values) == 0);
        CHECK(values[0] == 101 && values[1] == 20);
        CHECK(mock_setprio_calls == 0);
        CHECK(dtape_sync_ipc_linux_policy(&owner, nullptr) == 0);
        CHECK(mock_setprio_calls == 0);
    }

    /* 2. values[3] <= values[1] (equal and lower donor priority) -> no setpriority. */
    reset_mocks();
    mock_owner_nice = -5; /* priority = 25 */
    mock_donor_nice = 0;  /* priority = 20 */
    {
        int values[4] = {-1, -1, -1, -1};
        CHECK(dtape_sync_ipc_linux_check(&owner, &donor, values) == 0);
        CHECK(values[1] == 25 && values[3] == 20);
        CHECK(mock_setprio_calls == 0);
        CHECK(dtape_sync_ipc_linux_policy(&owner, &donor) == 0);
        CHECK(mock_setprio_calls == 0);
    }
    reset_mocks();
    {
        int values[4] = {-1, -1, -1, -1};
        CHECK(dtape_sync_ipc_linux_check(&owner, &donor, values) == 0);
        CHECK(values[1] == 20 && values[3] == 20);
        CHECK(mock_setprio_calls == 0);
    }

    /* 3. values[3] > values[1] and setpriority == 0 -> updates values[1] and returns 0. */
    reset_mocks();
    mock_owner_nice = 0;  /* priority = 20 */
    mock_donor_nice = -4; /* priority = 24 */
    {
        int values[4] = {-1, -1, -1, -1};
        CHECK(dtape_sync_ipc_linux_check(&owner, &donor, values) == 0);
        CHECK(mock_setprio_calls == 1);
        CHECK(mock_setprio_last_which == PRIO_PROCESS);
        CHECK(mock_setprio_last_who == 101U);
        CHECK(mock_setprio_last_nice == -4);
        CHECK(values[0] == 101 && values[1] == 24 && values[2] == 202 && values[3] == 24);
        CHECK(dtape_sync_ipc_linux_policy(&owner, &donor) == 0);
        /* Owner nice was updated by first call, so policy check sees 24 <= 24. */
        CHECK(mock_setprio_calls == 1);
    }

    /* 4. values[3] > values[1] and setpriority fails with EACCES -> mapped to 0. */
    reset_mocks();
    mock_owner_nice = 2;   /* priority = 18 */
    mock_donor_nice = -3;  /* priority = 23 */
    mock_setprio_rc = -1;
    mock_setprio_errno = EACCES;
    {
        int values[4] = {-1, -1, -1, -1};
        CHECK(dtape_sync_ipc_linux_check(&owner, &donor, values) == 0);
        CHECK(mock_setprio_calls == 1);
        CHECK(values[1] == 18 && values[3] == 23);
        CHECK(dtape_sync_ipc_linux_policy(&owner, &donor) == 0);
        CHECK(mock_setprio_calls == 2);
    }

    /* 5. values[3] > values[1] and setpriority fails with ESRCH / EPERM -> refuses (6 / 45). */
    reset_mocks();
    mock_owner_nice = 0;
    mock_donor_nice = -2;
    mock_setprio_rc = -1;
    mock_setprio_errno = ESRCH;
    {
        int values[4] = {-1, -1, -1, -1};
        CHECK(dtape_sync_ipc_linux_check(&owner, &donor, values) == 6);
        CHECK(mock_setprio_calls == 1);
        CHECK(dtape_sync_ipc_linux_policy(&owner, &donor) == 45);
        CHECK(mock_setprio_calls == 2);
    }
    reset_mocks();
    mock_owner_nice = 0;
    mock_donor_nice = -2;
    mock_setprio_rc = -1;
    mock_setprio_errno = EPERM;
    {
        int values[4] = {-1, -1, -1, -1};
        CHECK(dtape_sync_ipc_linux_check(&owner, &donor, values) == 6);
        CHECK(dtape_sync_ipc_linux_policy(&owner, &donor) == 45);
    }

    /* 6. Non-SCHED_OTHER or dead owner -> returns 3 / 45 without setpriority. */
    reset_mocks();
    mock_owner_policy = SCHED_FIFO;
    {
        int values[4] = {-1, -1, -1, -1};
        CHECK(dtape_sync_ipc_linux_check(&owner, &donor, values) == 3);
        CHECK(dtape_sync_ipc_linux_policy(&owner, &donor) == 45);
        CHECK(mock_setprio_calls == 0);
        CHECK(dtape_sync_ipc_linux_check(&dead_owner, &donor, values) == 3);
        CHECK(mock_setprio_calls == 0);
    }

    /* 7. Non-SCHED_OTHER or failing getpriority donor -> returns 5 / 45 without setpriority. */
    reset_mocks();
    mock_donor_policy = SCHED_RR;
    {
        int values[4] = {-1, -1, -1, -1};
        CHECK(dtape_sync_ipc_linux_check(&owner, &donor, values) == 5);
        CHECK(dtape_sync_ipc_linux_policy(&owner, &donor) == 45);
        CHECK(mock_setprio_calls == 0);
    }
    reset_mocks();
    mock_donor_getprio_errno = ESRCH;
    {
        int values[4] = {-1, -1, -1, -1};
        CHECK(dtape_sync_ipc_linux_check(&owner, &donor, values) == 5);
        CHECK(dtape_sync_ipc_linux_policy(&owner, &donor) == 45);
        CHECK(mock_setprio_calls == 0);
    }

    return 0;
}
""",
                encoding="utf-8",
            )
            mocks_o = tmp_path / "mocks.o"
            v68_o = tmp_path / "v68.o"
            harness_o = tmp_path / "harness.o"
            binary = tmp_path / "v68_test"

            subprocess.run(
                ["cc", "-O2", "-Wall", "-Wextra", "-Werror", "-c", str(mocks_c), "-o", str(mocks_o)],
                check=True,
            )
            subprocess.run(
                [
                    "c++",
                    "-O2",
                    "-std=c++17",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-I",
                    str(tmp_path / "include"),
                    "-I",
                    str(ROOT / "native"),
                    "-c",
                    str(ROOT / "native/workloop_sync_ipc_linux_v68.cpp"),
                    "-o",
                    str(v68_o),
                ],
                check=True,
            )
            subprocess.run(
                [
                    "c++",
                    "-O2",
                    "-std=c++17",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-I",
                    str(tmp_path / "include"),
                    "-c",
                    str(harness_cpp),
                    "-o",
                    str(harness_o),
                ],
                check=True,
            )
            subprocess.run(
                ["c++", str(harness_o), str(v68_o), str(mocks_o), "-o", str(binary)],
                check=True,
            )
            res = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr)


if __name__ == "__main__":
    unittest.main()
