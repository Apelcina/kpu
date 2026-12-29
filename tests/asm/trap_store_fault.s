# Stores outside memory trap.
# EXPECT-EXIT: 125
# EXPECT-ERR: store fault at 0xfffffffc

        li   a0, 0xfffffffc
        sw   zero, 0(a0)
