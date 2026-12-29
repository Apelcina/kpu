# Benchmark: C-style string functions, one byte at a time. Each round makes a
# string, then runs strlen, strcpy, strcmp, an uppercase loop and a hash. The
# expected hash is computed in Python in tests/test_bench_results.py.
# EXPECT-OUT: 314108590

.equ LENGTH, 1023
.equ ROUNDS, 200

        li   s0, ROUNDS
        li   s1, 0              # hash
        li   s2, 'a'            # next letter, carries on between rounds
round:
        la   t0, source
        li   t1, LENGTH
        li   t2, 'z'
make:   sb   s2, 0(t0)
        addi t0, t0, 1
        addi s2, s2, 7
        ble  s2, t2, no_wrap
        addi s2, s2, -26
no_wrap:
        addi t1, t1, -1
        bnez t1, make
        sb   zero, 0(t0)

        la   a0, source
        call strlen
        add  s1, s1, a0
        la   a0, copy
        la   a1, source
        call strcpy
        la   a0, copy
        la   a1, source
        call strcmp
        bnez a0, failed
        la   a0, copy
        call upper
        la   a0, copy
        mv   a1, s1
        call hash
        mv   s1, a0

        addi s0, s0, -1
        bnez s0, round

        mv   a0, s1
        li   a7, 2
        ecall
        li   a0, '\n'
        li   a7, 1
        ecall
        li   a0, 0
        li   a7, 0
        ecall
failed:
        li   a0, 1
        li   a7, 0
        ecall

# a0 = length of the string at a0
strlen:
        mv   t0, a0
sl_loop:
        lbu  t1, 0(t0)
        beqz t1, sl_end
        addi t0, t0, 1
        j    sl_loop
sl_end: sub  a0, t0, a0
        ret

# copy the string at a1 to a0
strcpy:
        lbu  t1, 0(a1)
        sb   t1, 0(a0)
        addi a1, a1, 1
        addi a0, a0, 1
        bnez t1, strcpy
        ret

# a0 = 0 if the strings at a0 and a1 are equal, else the difference
strcmp:
        lbu  t1, 0(a0)
        lbu  t2, 0(a1)
        bne  t1, t2, sc_end
        addi a0, a0, 1
        addi a1, a1, 1
        bnez t1, strcmp
sc_end: sub  a0, t1, t2
        ret

# turn the letters m to z of the string at a0 into capitals
upper:
        li   t2, 'm'
up_loop:
        lbu  t1, 0(a0)
        beqz t1, up_end
        blt  t1, t2, up_next
        addi t1, t1, -32
        sb   t1, 0(a0)
up_next:
        addi a0, a0, 1
        j    up_loop
up_end: ret

# a0 = hash of the string at a0, starting from a1
hash:
        li   t2, 31
ha_loop:
        lbu  t1, 0(a0)
        beqz t1, ha_end
        mul  a1, a1, t2
        add  a1, a1, t1
        addi a0, a0, 1
        j    ha_loop
ha_end: mv   a0, a1
        ret

source: .space LENGTH + 1
copy:   .space LENGTH + 1
