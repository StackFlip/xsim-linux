#!/usr/bin/env python3
"""Run a child, or attach to a process, under a bounded setpriority trace."""
import subprocess
import sys

TRACE = ['-f', '-qq', '-e', 'trace=setpriority']


def command(output, program):
    return ['strace', *TRACE, '-o', str(output), *program]


def attach_command(output, pid, seconds=15):
    """Attach to every thread of pid; SIGINT detaches after seconds."""
    return ['timeout', '--signal=INT', '--kill-after=3', str(seconds),
            'strace', *TRACE, '-p', str(pid), '-o', str(output)]


if __name__ == '__main__':
    raise SystemExit(subprocess.call(command(sys.argv[1], sys.argv[2:])))
