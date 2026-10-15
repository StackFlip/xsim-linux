/* Source-isolated policy contract tests. Task leases and Linux observations are
 * controlled dependencies here, not evidence of integrated server authority. */
#include "policy-fixture.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static struct dtape_task task;
static dtape_thread_t owner;
static dtape_thread_policy_observation_t observation;
static struct dtape_task_policy_thread_snapshot snapshot;
static int lease_result, end_result, observer_result, snapshots, leases;
static bool held, invalidate_on_end, require_tentative_cache;
static bool schedule_nested, nested_invalidate;
static int nested_release, nested_return;
static int prepare(void);
int dtape_task_policy_thread_snapshot(dtape_task_t *t, struct dtape_task_policy_thread_snapshot *out) {
    assert(t == &task && held); snapshots++; *out = snapshot; return 0;
}
int dtape_task_policy_thread_lease_begin(dtape_task_t *t, uint64_t generation, uint64_t *cookie) {
    assert(t == &task); leases++;
    if (lease_result) return lease_result;
    if (held || generation != snapshot.generation) return 46;
    held = true; *cookie = 91; return 0;
}
int dtape_task_policy_thread_lease_end(dtape_task_t *t, uint64_t cookie) {
    assert(t == &task && cookie == 91 && held);
    if (require_tentative_cache) assert(owner.policy_cached_requested_qos == 0);
    int current_result = end_result;
    held = false;
    if (invalidate_on_end) dtape_thread_policy_invalidate(&owner);
    if (schedule_nested) {
        schedule_nested = false;
        if (nested_invalidate) dtape_thread_policy_invalidate(&owner);
        end_result = nested_release;
        nested_return = prepare();
        end_result = current_result;
    }
    return current_result;
}
int dtape_thread_policy_observe_linux(dtape_thread_t *t, uint64_t generation,
                                    dtape_thread_policy_observation_t *out) {
    assert(t == &owner && generation == snapshot.generation && held);
    if (observer_result) return observer_result;
    *out = observation; return 0;
}

static void reset(void) {
    memset(&owner, 0, sizeof(owner)); owner.xnu_thread.active = true;
    owner.xnu_thread.task = &task;
    observation = (dtape_thread_policy_observation_t){19, 22, 23, 101, 101, 400, 400, 0, 0, 7};
    snapshot = (struct dtape_task_policy_thread_snapshot){19, 2 | 64, 1, 1, 5};
    lease_result = end_result = observer_result = snapshots = leases = 0; held = invalidate_on_end = require_tentative_cache = false;
    schedule_nested = nested_invalidate = false; nested_release = 0; nested_return = -1;
}
static int prepare(void) { return dtape_thread_policy_prepare_legacy(&owner, &observation, 5); }
static int get(int *tier) {
    thread_qos_policy_data_t policy = {-99, -98}; unsigned count = 2; int def = 0;
    int result = thread_policy_get(&owner.xnu_thread, THREAD_QOS_POLICY, (int *)&policy, &count, &def);
    assert(count == 2 && def == 0);
    if (result) assert(policy.qos_tier == -99 && policy.tier_importance == -98);
    else assert(policy.tier_importance == 0);
    *tier = policy.qos_tier; return result;
}
static void getter_controls(void) {
    int words[16], before[16];
    unsigned count; int def;
    // Static defaults remain available for untracked/initproc/unsupported tasks.
    for (int mode = 0; mode < 3; mode++) {
        reset();
        if (mode == 1) observer_result = 46; // The actual initproc observer refuses LEGACY.
        if (mode == 2) { snapshot.known_fields = 0; snapshot.implemented_effects = 0; lease_result = 46; }
        for (int i = 0; i < 16; i++) words[i] = before[i] = 100 + i;
        count = 16; def = 1;
        assert(thread_policy_get(&owner.xnu_thread, THREAD_QOS_POLICY, words, &count, &def) == 0);
        assert(count == 2 && def == 1 && words[0] == 0 && words[1] == 0);
        assert(!memcmp(words + 2, before + 2, 14 * sizeof(int)) && leases == 0 && snapshots == 0);
        assert(owner.policy_epoch == 0 && !owner.policy_legacy_valid && owner.policy_cached_requested_qos == 0);
    }
    reset(); assert(prepare() == 0);
    for (int i = 0; i < 16; i++) words[i] = before[i] = 200 + i;
    count = 16; def = 0;
    assert(thread_policy_get(&owner.xnu_thread, THREAD_QOS_POLICY, words, &count, &def) == 0);
    assert(count == 2 && words[0] == 4 && words[1] == 0 && def == 0);
    assert(!memcmp(words + 2, before + 2, 14 * sizeof(int)));
    // Failure never widens the reply or touches output, including static defaults.
    for (int default_value = 0; default_value <= 1; default_value++) {
        reset(); owner.xnu_thread.active = false;
        memcpy(words, before, sizeof(words)); count = 16; def = default_value;
        assert(thread_policy_get(&owner.xnu_thread, THREAD_QOS_POLICY, words, &count, &def) == 37);
        assert(count == 16 && def == default_value && !memcmp(words, before, sizeof(words)));
        count = 1;
        assert(thread_policy_get(&owner.xnu_thread, THREAD_QOS_POLICY, words, &count, &def) == 4);
        assert(count == 1 && !memcmp(words, before, sizeof(words)));
    }
    reset(); memcpy(words, before, sizeof(words)); count = 16; def = 0;
    assert(thread_policy_get(&owner.xnu_thread, THREAD_QOS_POLICY, words, &count, &def) == 46);
    assert(count == 16 && !memcmp(words, before, sizeof(words)));
}

static void epoch_controls(void) {
    // Execute B inside A's lease_end after admission is released. Identical
    // observations must not let A restore over B's independently owned success.
    for (int outer = 0; outer < 2; outer++) {
        for (int inner = 0; inner < 2; inner++) {
            reset(); end_result = outer ? 46 : 0;
            schedule_nested = true; nested_release = inner ? 46 : 0;
            assert(prepare() == 46);
            assert(nested_return == (inner ? 46 : 0));
            assert(owner.policy_epoch == 2);
            assert(owner.policy_legacy_valid == !inner);
            assert(thread_get_requested_qos(&owner.xnu_thread, NULL) == (inner ? 0 : 4));
            assert(owner.xnu_thread.requested_policy.thrp_qos == (inner ? 0 : 4));
        }
    }
    reset(); end_result = 46; schedule_nested = nested_invalidate = true;
    assert(prepare() == 46 && nested_return == 0 && owner.policy_epoch == 3);
    assert(thread_get_requested_qos(&owner.xnu_thread, NULL) == 4);
    dtape_thread_policy_invalidate(&owner);
    uint64_t invalidated = owner.policy_epoch; end_result = 0;
    assert(prepare() == 0 && owner.policy_epoch == invalidated + 1);
    reset(); assert(prepare() == 0); end_result = 46; schedule_nested = true;
    int tier;
    assert(get(&tier) == 46 && nested_return == 0 && owner.policy_epoch == 2);
    assert(thread_get_requested_qos(&owner.xnu_thread, NULL) == 4);
    reset(); owner.policy_epoch = UINT64_MAX - 1;
    assert(prepare() == 3 && owner.policy_epoch == UINT64_MAX);
    assert(prepare() == 3 && owner.policy_epoch == UINT64_MAX && !owner.policy_legacy_valid);
}

int main(void) {
    int tier;
    getter_controls();
    epoch_controls();
    reset(); lease_result = 46;
    assert(prepare() == 46 && !owner.policy_legacy_valid && snapshots == 0);
    reset(); snapshot.known_fields = 2; assert(prepare() == 46 && !owner.policy_legacy_valid && !held);
    reset(); snapshot.implemented_effects = 0; assert(prepare() == 46 && !owner.policy_legacy_valid);
    reset(); snapshot.apptype = 0; assert(prepare() == 46);
    reset(); snapshot.qos_ceiling = 4; assert(prepare() == 46);
    reset(); observer_result = 5; assert(prepare() == 5 && !owner.policy_legacy_valid);
    reset(); owner.xnu_thread.requested_policy.thrp_qos_promote = 5; assert(prepare() == 46);
    reset(); owner.xnu_thread.effective_policy.thep_darwinbg = 1; assert(prepare() == 46);
    reset(); owner.xnu_thread.requested_policy.thrp_qos_relprio = 1; assert(prepare() == 46);
    reset(); owner.xnu_thread.active = false; assert(prepare() == 37);
    reset(); end_result = 46; require_tentative_cache = true; assert(prepare() == 46 && !owner.policy_legacy_valid);
    assert(owner.xnu_thread.requested_policy.thrp_qos == 0 && owner.xnu_thread.effective_policy.thep_qos == 0);
    assert(thread_get_requested_qos(&owner.xnu_thread, NULL) == 0);
    reset(); dtape_thread_policy_observation_t stale = observation; stale.nice_value++;
    assert(dtape_thread_policy_prepare_legacy(&owner, &stale, 5) == 46 && !owner.policy_legacy_valid);
    reset(); invalidate_on_end = true; assert(prepare() == 46 && !owner.policy_legacy_valid);
    assert(thread_get_requested_qos(&owner.xnu_thread, NULL) == 0);
    reset(); require_tentative_cache = true; assert(prepare() == 0 && owner.policy_legacy_valid);
    require_tentative_cache = false;
    assert(owner.xnu_thread.requested_policy.thrp_qos == 4 && owner.xnu_thread.effective_policy.thep_qos == 4);
    assert(get(&tier) == 0 && tier == 4); assert(prepare() == 0);
    int rel = 9, lease_count = leases;
    assert(thread_get_requested_qos(&owner.xnu_thread, &rel) == 4 && rel == 0);
    assert(leases == lease_count);
    thread_qos_policy_data_t policy = {4, 0};
    assert(thread_policy_set(&owner.xnu_thread, THREAD_QOS_POLICY, (int *)&policy, 2) == 0);
    for (int qos = 0; qos < 7; qos++) {
        if (qos == 4) continue; policy.qos_tier = qos;
        assert(thread_policy_set(&owner.xnu_thread, THREAD_QOS_POLICY, (int *)&policy, 2) == 46);
    }
    policy.qos_tier = 4; policy.tier_importance = -1;
    assert(thread_policy_set(&owner.xnu_thread, THREAD_QOS_POLICY, (int *)&policy, 2) == 46);
    policy.tier_importance = 1;
    assert(thread_policy_set(&owner.xnu_thread, THREAD_QOS_POLICY, (int *)&policy, 2) == 4);
    policy.qos_tier = 99; policy.tier_importance = 0;
    assert(thread_policy_set(&owner.xnu_thread, THREAD_QOS_POLICY, (int *)&policy, 2) == 4);
    assert(thread_policy_set(&owner.xnu_thread, 2, (int *)&policy, 2) == 46);
    unsigned count = 1; int def = 0; policy.qos_tier = 123;
    assert(thread_policy_get(&owner.xnu_thread, THREAD_QOS_POLICY, (int *)&policy, &count, &def) == 4);
    assert(policy.qos_tier == 123 && count == 1);
    count = 2; def = 1;
    assert(thread_policy_get(&owner.xnu_thread, THREAD_QOS_POLICY, (int *)&policy, &count, &def) == 0);
    assert(policy.qos_tier == 0 && policy.tier_importance == 0 && def == 1);
    observation.nice_value++; assert(get(&tier) == 46);
    assert(thread_get_requested_qos(&owner.xnu_thread, NULL) == 0);
    reset(); assert(prepare() == 0); observation.thread_starttime++; assert(get(&tier) == 46);
    reset(); assert(prepare() == 0); observation.thread_eternal_id++; assert(get(&tier) == 46);
    reset(); assert(prepare() == 0); snapshot.generation++; assert(get(&tier) == 46);
    reset(); assert(prepare() == 0); dtape_thread_policy_invalidate(&owner);
    assert(thread_get_requested_qos(&owner.xnu_thread, NULL) == 0);
    reset(); assert(prepare() == 0); owner.xnu_thread.active = false;
    assert(get(&tier) == 37 && !owner.policy_legacy_valid);
    assert(thread_get_requested_qos(&owner.xnu_thread, NULL) == 0);
    reset(); assert(prepare() == 0); owner.xnu_thread.requested_policy.thrp_qos_promote = 5;
    assert(get(&tier) == 46 && !owner.policy_legacy_valid);
    assert(thread_get_requested_qos(&owner.xnu_thread, NULL) == 0);
    reset(); assert(prepare() == 0); owner.xnu_thread.effective_policy.thep_darwinbg = 1;
    assert(prepare() == 46 && !owner.policy_legacy_valid);
    assert(thread_get_requested_qos(&owner.xnu_thread, NULL) == 0);
    reset(); assert(prepare() == 0); observation.nice_value++;
    assert(prepare() == 46 && !owner.policy_legacy_valid);
    assert(thread_get_requested_qos(&owner.xnu_thread, NULL) == 0);
    reset(); assert(get(&tier) == 46);
    puts("PASS bounded LEGACY plus MIG count/canaries, static defaults/dead state, cache invalidation and same-observation attempt interleavings");
    return 0;
}
