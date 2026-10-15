/* Linux-only launcher for the owned display domain. Raise only this process's
 * scheduling limit, permanently drop credentials, then exec the real command.
 * Run through a privileged exec in xsim-display. Existing servers do not
 * inherit these limits and must be stopped by their owner before relaunch. */
#define _GNU_SOURCE
#include <errno.h>
#include <grp.h>
#include <linux/capability.h>
#include <stdio.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    if (argc < 2) {
        fprintf(stderr, "Usage: rtprio-exec program [arguments...]\n");
        return 2;
    }
    uid_t original_uid = getuid(), original_euid = geteuid();
    struct rlimit before, limit = {63, 63};
    if (getrlimit(RLIMIT_RTPRIO, &before) || setrlimit(RLIMIT_RTPRIO, &limit) ||
        setgroups(0, NULL) || setresgid(1000, 1000, 1000) || setresuid(1000, 1000, 1000)) {
        perror("rtprio-exec credential/limit preparation");
        return 3;
    }
    uid_t uid, euid, saved_uid;
    gid_t gid, egid, saved_gid;
    struct __user_cap_header_struct header = {.version = _LINUX_CAPABILITY_VERSION_3};
    struct __user_cap_data_struct caps[2] = {{0}};
    if (getresuid(&uid, &euid, &saved_uid) || getresgid(&gid, &egid, &saved_gid) ||
        syscall(SYS_capget, &header, caps) || getrlimit(RLIMIT_RTPRIO, &limit)) {
        perror("rtprio-exec identity verification");
        return 4;
    }
    if (uid != 1000 || euid != 1000 || saved_uid != 1000 || gid != 1000 || egid != 1000 ||
        saved_gid != 1000 || caps[0].effective || caps[1].effective ||
        caps[0].permitted || caps[1].permitted || limit.rlim_cur != 63 || limit.rlim_max != 63) {
        fprintf(stderr, "rtprio-exec identity or scheduling limit mismatch\n");
        return 5;
    }
    fprintf(stderr, "{\"launcher\":\"rtprio-exec\",\"original_uid\":%u,\"original_euid\":%u,"
            "\"uid\":%u,\"euid\":%u,\"saved_uid\":%u,\"gid\":%u,\"egid\":%u,\"saved_gid\":%u,"
            "\"tid\":%ld,\"effective_capabilities\":0,\"permitted_capabilities\":0,"
            "\"previous_rtprio_soft\":%lu,\"previous_rtprio_hard\":%lu,"
            "\"rtprio_soft\":63,\"rtprio_hard\":63}\n",
            original_uid, original_euid, uid, euid, saved_uid, gid, egid, saved_gid,
            syscall(SYS_gettid), (unsigned long)before.rlim_cur, (unsigned long)before.rlim_max);
    execvp(argv[1], argv + 1);
    perror("rtprio-exec execvp");
    return 126;
}
