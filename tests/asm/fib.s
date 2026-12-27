# Iterative and recursive Fibonacci: exercises calls, the stack (callee-saved
# registers and lr), and the print-int ecall.
# EXPECT-OUT: 6765
# EXPECT-OUT: 610
# EXPECT-EXIT: 0

_start:
        li   a0, 20
        call fib_iter
        call print_line
        li   a0, 15
        call fib_rec
        call print_line
        li   a0, 0
        li   a7, 0
        ecall

# a0 = fib(a0), iterative
fib_iter:
        li   t0, 0              # fib(i)
        li   t1, 1              # fib(i + 1)
fi_loop:
        beqz a0, fi_done
        add  t2, t0, t1
        mv   t0, t1
        mv   t1, t2
        addi a0, a0, -1
        j    fi_loop
fi_done:
        mv   a0, t0
        ret

# a0 = fib(a0), recursive
fib_rec:
        li   t0, 2
        blt  a0, t0, fr_base    # fib(0) = 0, fib(1) = 1
        addi sp, sp, -16
        sw   lr, 12(sp)
        sw   s0, 8(sp)
        sw   s1, 4(sp)
        mv   s0, a0
        addi a0, s0, -1
        call fib_rec
        mv   s1, a0
        addi a0, s0, -2
        call fib_rec
        add  a0, a0, s1
        lw   s1, 4(sp)
        lw   s0, 8(sp)
        lw   lr, 12(sp)
        addi sp, sp, 16
fr_base:
        ret

# print a0 in decimal, then a newline
print_line:
        li   a7, 2
        ecall
        li   a0, '\n'
        li   a7, 1
        ecall
        ret
