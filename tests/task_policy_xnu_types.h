/* Exact requested/effective structures from pinned darlingserver XNU
 * osfmk/mach/task_policy.h; source field layout is exercised, not a model.
 * Extract SHA256 c28c9a45233a128334a47ddd2639daf15750db1052689ef6f5bdc589beb7eb33 */
struct task_requested_policy {
	uint64_t        trp_int_darwinbg        :1,     /* marked as darwinbg via setpriority */
	    trp_ext_darwinbg        :1,
	    trp_int_iotier          :2,                 /* IO throttle tier */
	    trp_ext_iotier          :2,
	    trp_int_iopassive       :1,                 /* should IOs cause lower tiers to be throttled */
	    trp_ext_iopassive       :1,
	    trp_bg_iotier           :2,                 /* what IO throttle tier should apply to me when I'm darwinbg? (pushed to threads) */
	    trp_terminated          :1,                 /* all throttles should be removed for quick exit or SIGTERM handling */
	    trp_base_latency_qos    :3,                 /* Timer latency QoS */
	    trp_base_through_qos    :3,                 /* Computation throughput QoS */

	    trp_apptype             :3,                 /* What apptype did launchd tell us this was (inherited) */
	    trp_boosted             :1,                 /* Has a non-zero importance assertion count */
	    trp_role                :5,                 /* task's system role */
	    trp_over_latency_qos    :3,                 /* Timer latency QoS override */
	    trp_over_through_qos    :3,                 /* Computation throughput QoS override */
	    trp_sfi_managed         :1,                 /* SFI Managed task */
	    trp_qos_clamp           :3,                 /* task qos clamp */

	/* suppression policies (non-embedded only) */
	    trp_sup_active          :1,                 /* Suppression is on */
	    trp_sup_lowpri_cpu      :1,                 /* Wants low priority CPU (MAXPRI_THROTTLE) */
	    trp_sup_timer           :3,                 /* Wanted timer throttling QoS tier */
	    trp_sup_disk            :1,                 /* Wants disk throttling */
	    trp_sup_throughput      :3,                 /* Wants throughput QoS tier */
	    trp_sup_cpu             :1,                 /* Wants suppressed CPU priority (MAXPRI_SUPPRESSED) */
	    trp_sup_bg_sockets      :1,                 /* Wants background sockets */

	    trp_reserved            :17;
};

struct task_effective_policy {
	uint64_t        tep_darwinbg            :1,     /* marked as 'background', and sockets are marked bg when created */
	    tep_lowpri_cpu          :1,                 /* cpu priority == MAXPRI_THROTTLE */
	    tep_io_tier             :2,                 /* effective throttle tier */
	    tep_io_passive          :1,                 /* should IOs cause lower tiers to be throttled */
	    tep_all_sockets_bg      :1,                 /* All existing sockets in process are marked as bg (thread: all created by thread) */
	    tep_new_sockets_bg      :1,                 /* Newly created sockets should be marked as bg */
	    tep_bg_iotier           :2,                 /* What throttle tier should I be in when darwinbg is set? */
	    tep_terminated          :1,                 /* all throttles have been removed for quick exit or SIGTERM handling */
	    tep_qos_ui_is_urgent    :1,                 /* bump UI-Interactive QoS up to the urgent preemption band */
	    tep_latency_qos         :3,                 /* Timer latency QoS level */
	    tep_through_qos         :3,                 /* Computation throughput QoS level */

	    tep_tal_engaged         :1,                 /* TAL mode is in effect */
	    tep_watchers_bg         :1,                 /* watchers are BG-ed */
	    tep_sup_active          :1,                 /* suppression behaviors are in effect */
	    tep_role                :4,                 /* task's system role */
	    tep_suppressed_cpu      :1,                 /* cpu priority == MAXPRI_SUPPRESSED (trumped by lowpri_cpu) */
	    tep_sfi_managed         :1,                 /* SFI Managed task */
	    tep_live_donor          :1,                 /* task is a live importance boost donor */
	    tep_qos_clamp           :3,                 /* task qos clamp (applies to qos-disabled threads too) */
	    tep_qos_ceiling         :3,                 /* task qos ceiling (applies to only qos-participating threads) */
	    tep_adaptive_bg         :1,                 /* task is bg solely due to the adaptive daemon clamp */

	    tep_reserved            :30;
};

