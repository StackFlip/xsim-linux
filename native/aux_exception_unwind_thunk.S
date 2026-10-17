// xsim-linux control thunks. Each mirrors the shape of libdispatch's
// _dispatch_client_callout (push rbp; mov rbp,rsp; call *%rsi; pop rbp; ret)
// and carries a correctly linked DW_EH_PE_indirect|pcrel|sdata4 (0x9b) CIE
// personality. The .cfi_escape nop forces the DWARF compact-unwind mode so
// libunwind takes the same getInfoFromDwarfSection/parseCIE path it takes for
// the original libdispatch callout. No Apple file is involved.
	.text
	.globl _xsim_callout_continue
	.p2align 4, 0x90
_xsim_callout_continue:
	.cfi_startproc
	.cfi_personality 0x9b, _xsim_personality_continue
	.cfi_escape 0x00
	pushq %rbp
	.cfi_def_cfa_offset 16
	.cfi_offset %rbp, -16
	movq %rsp, %rbp
	.cfi_def_cfa_register %rbp
	callq *%rsi
	popq %rbp
	.cfi_def_cfa %rsp, 8
	retq
	.cfi_endproc

	.globl _xsim_callout_fatal
	.p2align 4, 0x90
_xsim_callout_fatal:
	.cfi_startproc
	.cfi_personality 0x9b, _xsim_personality_fatal
	.cfi_escape 0x00
	pushq %rbp
	.cfi_def_cfa_offset 16
	.cfi_offset %rbp, -16
	movq %rsp, %rbp
	.cfi_def_cfa_register %rbp
	callq *%rsi
	popq %rbp
	.cfi_def_cfa %rsp, 8
	retq
	.cfi_endproc

.subsections_via_symbols
