# Benchmark: recursive Fibonacci. Mostly calls, returns and stack traffic.
# EXPECT-OUT: 196418

        li   a0, 27
        call fib
        li   a7, 2              # print the result
        ecall
        li   a0, '\n'
        li   a7, 1
        ecall
        li   a0, 0
        li   a7, 0
        ecall

# a0 = fib(a0)
fib:
        li   t0, 2
        blt  a0, t0, fib_ret    # fib(0) = 0, fib(1) = 1
        addi sp, sp, -16
        sw   lr, 12(sp)
        sw   s0, 8(sp)
        sw   s1, 4(sp)
        mv   s0, a0
        addi a0, s0, -1
        call fib
        mv   s1, a0
        addi a0, s0, -2
        call fib
        add  a0, a0, s1
        lw   s1, 4(sp)
        lw   s0, 8(sp)
        lw   lr, 12(sp)
        addi sp, sp, 16
fib_ret:
        ret
