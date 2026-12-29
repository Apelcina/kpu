# Running into zeroed memory traps.
# EXPECT-EXIT: 125
# EXPECT-ERR: illegal instruction at 0x00000004

        nop
        .word 0
