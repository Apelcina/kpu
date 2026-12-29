# Misaligned loads trap.
# EXPECT-EXIT: 125
# EXPECT-ERR: misaligned load at 0x00000002

        li   a0, 2
        lw   a1, 0(a0)
