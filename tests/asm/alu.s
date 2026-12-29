# Self-checking edge cases for arithmetic, logic, memory and control flow.
# On failure the program exits with the number of the failing check.
# EXPECT-OUT: alu: all passed
# EXPECT-EXIT: 0

        .equ INT_MIN, 0x80000000

        li   s0, 1                      # add wraps around
        li   a0, 0xffffffff
        li   a1, 1
        add  t0, a0, a1
        li   t1, 0
        bne  t0, t1, fail

        li   s0, 2                      # sub goes negative
        li   a0, 5
        li   a1, 7
        sub  t0, a0, a1
        li   t1, -2
        bne  t0, t1, fail

        li   s0, 3                      # sra keeps the sign
        li   a0, INT_MIN
        li   a1, 4
        sra  t0, a0, a1
        li   t1, 0xf8000000
        bne  t0, t1, fail

        li   s0, 4                      # srl shifts in zeros
        srl  t0, a0, a1
        li   t1, 0x08000000
        bne  t0, t1, fail

        li   s0, 5                      # register shift amount is mod 32
        li   a0, 3
        li   a1, 33
        sll  t0, a0, a1
        li   t1, 6
        bne  t0, t1, fail

        li   s0, 6                      # slt is signed
        li   a0, -1
        li   a1, 1
        slt  t0, a0, a1
        li   t1, 1
        bne  t0, t1, fail

        li   s0, 7                      # sltu is unsigned
        sltu t0, a0, a1
        bne  t0, zero, fail

        li   s0, 8                      # mul keeps the low 32 bits
        li   a0, 0x10000
        mul  t0, a0, a0
        bne  t0, zero, fail

        li   s0, 9                      # mulhu gives the high 32 bits
        mulhu t0, a0, a0
        li   t1, 1
        bne  t0, t1, fail

        li   s0, 10                     # mulh is signed
        li   a0, -2
        li   a1, 3
        mulh t0, a0, a1
        li   t1, -1
        bne  t0, t1, fail

        li   s0, 11                     # div truncates toward zero
        li   a0, -7
        li   a1, 2
        div  t0, a0, a1
        li   t1, -3
        bne  t0, t1, fail

        li   s0, 12                     # rem takes the dividend's sign
        rem  t0, a0, a1
        li   t1, -1
        bne  t0, t1, fail

        li   s0, 13                     # x / 0 = -1
        div  t0, a0, zero
        li   t1, -1
        bne  t0, t1, fail

        li   s0, 14                     # x % 0 = x
        rem  t0, a0, zero
        bne  t0, a0, fail

        li   s0, 15                     # INT_MIN / -1 = INT_MIN
        li   a0, INT_MIN
        li   a1, -1
        div  t0, a0, a1
        bne  t0, a0, fail

        li   s0, 16                     # INT_MIN % -1 = 0
        rem  t0, a0, a1
        bne  t0, zero, fail

        li   s0, 17                     # divu is unsigned
        li   a0, 0xffffffff
        li   a1, 2
        divu t0, a0, a1
        li   t1, 0x7fffffff
        bne  t0, t1, fail

        li   s0, 18                     # remu x % 0 = x
        li   a0, 7
        remu t0, a0, zero
        bne  t0, a0, fail

        li   s0, 19                     # andi zero-extends its immediate
        li   a0, 0xffffffff
        andi t0, a0, 0x8000
        li   t1, 0x8000
        bne  t0, t1, fail

        li   s0, 20                     # sltiu sign-extends, compares unsigned
        li   a0, 5
        sltiu t0, a0, -1
        li   t1, 1
        bne  t0, t1, fail

        li   s0, 21                     # slti is signed
        li   a0, -5
        slti t0, a0, -4
        li   t1, 1
        bne  t0, t1, fail

        li   s0, 22                     # srai by 31
        li   a0, INT_MIN
        srai t0, a0, 31
        li   t1, -1
        bne  t0, t1, fail

        li   s0, 23                     # lui
        lui  t0, 0x1234
        li   t1, 0x12340000
        bne  t0, t1, fail

        li   s0, 24                     # byte loads: sign and zero extension
        la   a2, buf
        li   a0, 0x80
        sb   a0, 0(a2)
        lb   t0, 0(a2)
        li   t1, 0xffffff80
        bne  t0, t1, fail
        lbu  t0, 0(a2)
        bne  t0, a0, fail

        li   s0, 25                     # halfword loads
        li   a0, 0x8001
        sh   a0, 2(a2)
        lh   t0, 2(a2)
        li   t1, 0xffff8001
        bne  t0, t1, fail
        lhu  t0, 2(a2)
        bne  t0, a0, fail

        li   s0, 26                     # word store/load, little-endian bytes
        li   a0, 0xdeadbeef
        sw   a0, 4(a2)
        lw   t0, 4(a2)
        bne  t0, a0, fail
        lbu  t0, 4(a2)
        li   t1, 0xef
        bne  t0, t1, fail

        li   s0, 27                     # writes to r0 are dropped
        addi zero, zero, 5
        mv   t0, zero
        bne  t0, zero, fail

        li   s0, 28                     # jalr links pc + 4
        la   t2, target
        jalr t3, 0(t2)
back:   la   t1, back
        bne  t3, t1, fail

        li   s0, 29                     # bge is signed, bgeu is unsigned
        li   a0, -1
        li   a1, 1
        bge  a0, a1, fail
        bgeu a0, a1, ok29
        j    fail
ok29:
        li   s0, 30                     # bgt/ble pseudos swap operands
        bgt  a1, a0, ok30
        j    fail
ok30:   ble  a1, a0, fail

        li   s0, 31                     # and, or, xor
        li   a0, 0xff00ff00
        li   a1, 0x0ff00ff0
        and  t0, a0, a1
        li   t1, 0x0f000f00
        bne  t0, t1, fail
        or   t0, a0, a1
        li   t1, 0xfff0fff0
        bne  t0, t1, fail
        xor  t0, a0, a1
        li   t1, 0xf0f0f0f0
        bne  t0, t1, fail

        li   s0, 32                     # xori zero-extends its immediate
        xori t0, a0, 0xffff
        li   t1, 0xff0000ff
        bne  t0, t1, fail

        li   s0, 33                     # slli, srli
        li   a0, 0x80000001
        slli t0, a0, 4
        li   t1, 0x10
        bne  t0, t1, fail
        srli t0, a0, 4
        li   t1, 0x08000000
        bne  t0, t1, fail

        li   s0, 34                     # not, neg pseudos
        li   a0, 5
        not  t0, a0
        li   t1, -6
        bne  t0, t1, fail
        neg  t0, a0
        li   t1, -5
        bne  t0, t1, fail

        # all checks passed: print the message and exit(0)
        la   s1, passed
        li   a7, 1
ploop:  lbu  a0, 0(s1)
        beqz a0, pdone
        ecall
        addi s1, s1, 1
        j    ploop
pdone:  li   a0, 0
        li   a7, 0
        ecall

target: jr   t3                         # return to `back`

fail:   mv   a0, s0
        li   a7, 0
        ecall

passed: .asciz "alu: all passed\n"
        .balign 4
buf:    .space 8
