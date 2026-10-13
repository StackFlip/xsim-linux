/* Execute a source-owned diagnostic with a real original task's Task4 right.
 * Only this helper's special port changes. No original process state changes. */
#include <stdint.h>
extern uint32_t mach_task_self_;
extern int task_for_pid(uint32_t, int, uint32_t *);
extern int task_get_special_port(uint32_t, int, uint32_t *);
extern int task_set_special_port(uint32_t, int, uint32_t);
extern int task_info(uint32_t, int, void *, uint32_t *);
extern int mach_port_deallocate(uint32_t, uint32_t);
extern int printf(const char *, ...), fflush(void *), execv(const char *, char *const *);
extern int setenv(const char *, const char *, int), snprintf(char *, unsigned long, const char *, ...);
extern int *__error(void);
extern long strtol(const char *, char **, int);

int main(int argc, char **argv)
{
    if (argc < 7) return 64;
    char *end = 0;
    long pid = strtol(argv[1], &end, 10);
    if (!end || *end || pid <= 0 || pid > 0x7fffffff) return 64;
    uint32_t task = 0, context = 0, selected = 0, token[8] = {0}, count = 8;
    int result = task_for_pid(mach_task_self_, (int)pid, &task);
    if (!result) result = task_info(task, 15, token, &count);
    printf("Actual target audit pid=%ld result=%d count=%u token=%u,%u,%u,%u,%u,%u,%u,%u\n",
           pid, result, count, token[0], token[1], token[2], token[3],
           token[4], token[5], token[6], token[7]);
    if (!result && (count != 8 || token[5] != (uint32_t)pid)) result = 15;
    if (!result) result = task_get_special_port(task, 4, &context);
    if (!result) result = task_set_special_port(mach_task_self_, 4, context);
    if (!result) result = task_get_special_port(mach_task_self_, 4, &selected);
    printf("Actual original Task4 transfer pid=%ld result=%d context=%u selected=%u same_right=%d original_job_spawn_verified=0\n",
           pid, result, context, selected, context && context == selected); fflush(0);
    int valid = !result && context && context == selected;
    if (task) mach_port_deallocate(mach_task_self_, task);
    if (context) mach_port_deallocate(mach_task_self_, context);
    if (selected) mach_port_deallocate(mach_task_self_, selected);
    if (!valid) return 78;
    const char *roots[] = {"DYLD_ROOT_PATH", "IPHONE_SIMULATOR_ROOT", "SIMULATOR_ROOT"};
    const char *homes[] = {"HOME", "CFFIXED_USER_HOME", "SIMULATOR_SHARED_RESOURCES_DIRECTORY",
                           "IPHONE_SHARED_RESOURCES_DIRECTORY"};
    for (unsigned i = 0; i < sizeof(roots) / sizeof(roots[0]); ++i)
        if (setenv(roots[i], argv[2], 1)) return 78;
    for (unsigned i = 0; i < sizeof(homes) / sizeof(homes[0]); ++i)
        if (setenv(homes[i], argv[3], 1)) return 78;
    char temporary[4096];
    int length = snprintf(temporary, sizeof(temporary), "%s/tmp/", argv[3]);
    if (length < 0 || (unsigned)length >= sizeof(temporary) || setenv("TMPDIR", temporary, 1) ||
        setenv("DYLD_INSERT_LIBRARIES", argv[4], 1)) return 78;
    execv(argv[5], argv + 5);
    printf("Owned diagnostic exec errno=%d\n", *__error()); fflush(0);
    return 78;
}
