#define _GNU_SOURCE
#include <stdint.h>
#include <stdbool.h>
#include <assert.h>
#include <string.h>
#include <stdlib.h>
#include <stdio.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>
#include "spawnattr.h"
#define TASK_FOREGROUND_APPLICATION 1
#define TASK_BACKGROUND_APPLICATION 2
#define TASK_NONUI_APPLICATION 6
#define TASK_DEFAULT_APPLICATION 7
#define TASK_APPTYPE_APP_DEFAULT 1
#define TASK_APPTYPE_DAEMON_INTERACTIVE 2
#define TASK_APPTYPE_DAEMON_ADAPTIVE 3
#define TASK_APPTYPE_DAEMON_STANDARD 4
#define TASK_APPTYPE_DAEMON_BACKGROUND 5
typedef int ipc_importance_task_t;
#define ipc_importance_task_is_marked_donor(x) ((x)&1)
#define ipc_importance_task_is_marked_live_donor(x) (((x)>>1)&1)
#define ipc_importance_task_is_marked_receiver(x) (((x)>>2)&1)
#define ipc_importance_task_is_marked_denap_receiver(x) (((x)>>3)&1)
struct xtask {
 struct { int trp_apptype,trp_role,trp_boosted; } requested_policy;
 struct { int tep_role; } effective_policy;
 int task_imp_base;
};
typedef struct { struct xtask xnu_task; bool spawn_metadata_pending;
 uint32_t pending_nano,exec_nano,saved_pid; int pending_apptype,pending_role,dataless_policy;
} dtape_task_t;
typedef struct {int dataless_policy;} dtape_thread_t;
static void task_lock(struct xtask *t) {(void)t;}
static void task_unlock(struct xtask *t) {(void)t;}
