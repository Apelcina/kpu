# Print a greeting with the putchar ecall, then exit(0).
# EXPECT-OUT: Hello, KPU!
# EXPECT-EXIT: 0

        la   s0, msg
        li   a7, 1              # ecall service 1: putchar(a0)
loop:   lbu  a0, 0(s0)
        beqz a0, done
        ecall
        addi s0, s0, 1
        j    loop
done:   li   a0, 0
        li   a7, 0              # ecall service 0: exit(a0)
        ecall

msg:    .asciz "Hello, KPU!\n"
