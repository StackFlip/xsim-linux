/* Darwin's mincore accepts unaligned ranges. Query real Linux residency.
 * Linux/Darling x86_64 pages are 4096 bytes. Other flag and hole semantics
 * remain the existing backend's responsibility, not invented here. */
.text
.globl _xsim_mincore_range
_xsim_mincore_range:
    push %rbp
    mov %rsp, %rbp
    test %rsi, %rsi
    jz zero
    mov %rdi, %rax
    add %rsi, %rax
    jc invalid
    add $4095, %rax
    jc invalid
    mov %edi, %ecx
    and $4095, %ecx
    add %rcx, %rsi
    and $-4096, %rdi
    sub $16, %rsp
    xor %ecx, %ecx
    mov %rcx, %r8
    mov %rcx, %r9
    movl $27, (%rsp)
    call _linux_syscall
    test %eax, %eax
    jns done
    mov %eax, %edi
    call _errno_linux_to_bsd
 done:
    leave
    cltq
    ret
 invalid:
    mov $-22, %rax
    leave
    ret
 zero:
    xor %eax, %eax
    leave
    ret
.section .note.GNU-stack,"",@progbits
