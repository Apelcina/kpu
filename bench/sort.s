# Benchmark: quicksort of pseudo-random numbers. Hard-to-predict branches and
# scattered memory access. Each round fills the array, sorts it, checks the order and
# adds it to a hash; the expected hash is computed in Python in
# tests/test_bench_results.py.
# EXPECT-OUT: 166018936

.equ COUNT, 4096
.equ ROUNDS, 6

        li   s0, ROUNDS
        li   s1, 1              # random state
        li   s2, 0              # hash
        la   s3, array
        li   s4, 4 * COUNT
        add  s4, s3, s4         # end of the array
        li   s5, 1103515245
        li   s6, 12345
round:
        mv   t0, s3
fill:   mul  s1, s1, s5
        add  s1, s1, s6
        srli t1, s1, 1          # 0 .. 2^31 - 1
        sw   t1, 0(t0)
        addi t0, t0, 4
        bltu t0, s4, fill

        mv   a0, s3
        addi a1, s4, -4
        call quicksort

        mv   t0, s3
        li   t2, 0              # previous value
        li   t3, 31
check:  lw   t1, 0(t0)
        blt  t1, t2, unsorted
        mv   t2, t1
        mul  s2, s2, t3
        add  s2, s2, t1
        addi t0, t0, 4
        bltu t0, s4, check

        addi s0, s0, -1
        bnez s0, round

        mv   a0, s2
        li   a7, 2
        ecall
        li   a0, '\n'
        li   a7, 1
        ecall
        li   a0, 0
        li   a7, 0
        ecall
unsorted:
        li   a0, 1
        li   a7, 0
        ecall

# Sort the words from address a0 to address a1, both included.
quicksort:
        bgeu a0, a1, qs_ret
        addi sp, sp, -16
        sw   lr, 12(sp)
        sw   s0, 8(sp)
        sw   s1, 4(sp)
        mv   s1, a1
        sub  t0, a1, a0         # pivot = middle element
        srli t0, t0, 3
        slli t0, t0, 2
        add  t0, a0, t0
        lw   t0, 0(t0)
        mv   t1, a0             # left
        mv   t2, a1             # right
qs_left:
        lw   t3, 0(t1)
        bge  t3, t0, qs_right
        addi t1, t1, 4
        j    qs_left
qs_right:
        lw   t4, 0(t2)
        bge  t0, t4, qs_swap
        addi t2, t2, -4
        j    qs_right
qs_swap:
        bltu t2, t1, qs_split
        sw   t4, 0(t1)
        sw   t3, 0(t2)
        addi t1, t1, 4
        addi t2, t2, -4
        bgeu t2, t1, qs_left
qs_split:
        mv   s0, t1
        mv   a1, t2
        call quicksort          # a0 .. right
        mv   a0, s0
        mv   a1, s1
        call quicksort          # left .. a1
        lw   s1, 4(sp)
        lw   s0, 8(sp)
        lw   lr, 12(sp)
        addi sp, sp, 16
qs_ret:
        ret

        .balign 4
array:  .space 4 * COUNT
