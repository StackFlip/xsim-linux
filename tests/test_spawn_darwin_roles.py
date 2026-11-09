"""Exercise the production metadata hunk, including rollback and exact mapping."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SpawnDarwinRolesTests(unittest.TestCase):
    def test_production_metadata_stores_exact_roles_and_rejects_atomically(self):
        patch = (ROOT / 'native/patches/darlingserver-spawn-darwin-roles.patch').read_text()
        source = '\n'.join(line[1:] for line in patch.splitlines()
                           if line.startswith(('+', ' ')) and not line.startswith('+++'))
        start = source.index('int dtape_task_ui_spawn_metadata(')
        end = source.index('\n}', start) + 2
        body = source[start:end]
        prelude = '''
#include <stdint.h>
#include <stdbool.h>
#include <assert.h>
#include <string.h>
#define TASK_FOREGROUND_APPLICATION 1
#define TASK_BACKGROUND_APPLICATION 2
#define TASK_NONUI_APPLICATION 6
#define TASK_DEFAULT_APPLICATION 7
#define TASK_APPTYPE_APP_DEFAULT 1
#define TASK_APPTYPE_DAEMON_INTERACTIVE 2
#define TASK_APPTYPE_DAEMON_ADAPTIVE 3
#define TASK_APPTYPE_DAEMON_STANDARD 4
typedef int ipc_importance_task_t;
#define ipc_importance_task_is_marked_donor(x) ((x)&1)
#define ipc_importance_task_is_marked_live_donor(x) (((x)>>1)&1)
#define ipc_importance_task_is_marked_receiver(x) (((x)>>2)&1)
#define ipc_importance_task_is_marked_denap_receiver(x) (((x)>>3)&1)
struct xtask { struct { int trp_apptype; } requested_policy; int task_imp_base; };
typedef struct { struct xtask xnu_task; bool spawn_metadata_pending;
 uint32_t pending_nano, exec_nano; int pending_apptype, pending_role; } dtape_task_t;
static void task_lock(struct xtask *t) {(void)t;}
static void task_unlock(struct xtask *t) {(void)t;}
'''
        main = '''
int main(void) {
 const int mappings[]={0,1,7,6,2};
 for(int role=0;role<=4;role++) {
  dtape_task_t task={0}; uint64_t value=0;
  assert(dtape_task_ui_spawn_metadata(&task,6,1,0x100,role,&value)==0);
  assert(task.pending_role==mappings[role] && task.pending_apptype==1);
  assert(task.pending_nano==1 && task.spawn_metadata_pending);
  dtape_task_t before=task;
  assert(dtape_task_ui_spawn_metadata(&task,6,0,0x100,role,&value)==-16);
  assert(!memcmp(&task,&before,sizeof(task)));
  assert(dtape_task_ui_spawn_metadata(&task,7,0,0,0,&value)==0);
  assert(!task.spawn_metadata_pending);
 }
 for(int i=0;i<5;i++) {
  dtape_task_t task={0}, before=task; uint64_t value=999;
  const int roles[]={-1,5,6,7,2147483647};
  assert(dtape_task_ui_spawn_metadata(&task,6,0,0x100,roles[i],&value)==-45);
  assert(!memcmp(&task,&before,sizeof(task)) && value==999);
 }
 for(int role=1;role<=4;role++) {
  dtape_task_t task={0}; uint64_t value=0;
  assert(dtape_task_ui_spawn_metadata(&task,6,2,0x100,role,&value)==-45);
  assert(!task.spawn_metadata_pending);
  assert(dtape_task_ui_spawn_metadata(&task,6,0,0x500,role,&value)==-45);
  assert(!task.spawn_metadata_pending);
 }
 return 0;
}
'''
        with tempfile.TemporaryDirectory() as temporary:
            src = Path(temporary) / 'metadata.c'
            exe = Path(temporary) / 'metadata'
            src.write_text(prelude + body + main)
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-fsanitize=undefined', str(src), '-o', str(exe)], check=True)
            subprocess.run([str(exe)], check=True)
