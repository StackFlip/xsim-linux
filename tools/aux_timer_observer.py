"""GDB signal policy shared by the auxiliary timer captures and offline test."""

SIGNAL_POLICY = """set pagination off
set confirm off
set print thread-events off
handle SIGUSR1 nostop noprint pass
handle SIGUSR2 nostop noprint pass
handle SIG35 nostop noprint pass
handle SIG36 nostop noprint pass
handle SIG37 nostop noprint pass
handle SIGTRAP nostop noprint nopass
handle SIGSEGV stop print nopass
handle SIGINT stop print nopass
"""
