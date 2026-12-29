# Every conditional branch, taken and not taken, including mixed signs.
# On failure the program exits with the number of the failing check.
# EXPECT-EXIT: 0

        li   a0, 1
        li   a1, 2
        li   s0, 1
        beq  a0, a1, fail             # not taken
        li   s0, 2
        bne  a0, a1, ok2             # taken
        j    fail
ok2:
        li   s0, 3
        blt  a0, a1, ok3             # taken
        j    fail
ok3:
        li   s0, 4
        bge  a0, a1, fail             # not taken
        li   s0, 5
        bltu a0, a1, ok5             # taken
        j    fail
ok5:
        li   s0, 6
        bgeu a0, a1, fail             # not taken
        li   a0, 2
        li   a1, 1
        li   s0, 7
        beq  a0, a1, fail             # not taken
        li   s0, 8
        bne  a0, a1, ok8             # taken
        j    fail
ok8:
        li   s0, 9
        blt  a0, a1, fail             # not taken
        li   s0, 10
        bge  a0, a1, ok10             # taken
        j    fail
ok10:
        li   s0, 11
        bltu a0, a1, fail             # not taken
        li   s0, 12
        bgeu a0, a1, ok12             # taken
        j    fail
ok12:
        li   a0, 7
        li   a1, 7
        li   s0, 13
        beq  a0, a1, ok13             # taken
        j    fail
ok13:
        li   s0, 14
        bne  a0, a1, fail             # not taken
        li   s0, 15
        blt  a0, a1, fail             # not taken
        li   s0, 16
        bge  a0, a1, ok16             # taken
        j    fail
ok16:
        li   s0, 17
        bltu a0, a1, fail             # not taken
        li   s0, 18
        bgeu a0, a1, ok18             # taken
        j    fail
ok18:
        li   a0, -1
        li   a1, 1
        li   s0, 19
        beq  a0, a1, fail             # not taken
        li   s0, 20
        bne  a0, a1, ok20             # taken
        j    fail
ok20:
        li   s0, 21
        blt  a0, a1, ok21             # taken
        j    fail
ok21:
        li   s0, 22
        bge  a0, a1, fail             # not taken
        li   s0, 23
        bltu a0, a1, fail             # not taken
        li   s0, 24
        bgeu a0, a1, ok24             # taken
        j    fail
ok24:
        li   a0, 1
        li   a1, -1
        li   s0, 25
        beq  a0, a1, fail             # not taken
        li   s0, 26
        bne  a0, a1, ok26             # taken
        j    fail
ok26:
        li   s0, 27
        blt  a0, a1, fail             # not taken
        li   s0, 28
        bge  a0, a1, ok28             # taken
        j    fail
ok28:
        li   s0, 29
        bltu a0, a1, ok29             # taken
        j    fail
ok29:
        li   s0, 30
        bgeu a0, a1, fail             # not taken

        li   a0, 0
        li   a7, 0
        ecall
fail:   mv   a0, s0
        li   a7, 0
        ecall
