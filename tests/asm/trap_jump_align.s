# A misaligned jump target traps at fetch.
# EXPECT-EXIT: 125
# EXPECT-ERR: misaligned fetch at 0x00000006

        li   a0, 6
        jr   a0
