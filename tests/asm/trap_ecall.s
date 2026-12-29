# Unknown ecall services trap.
# EXPECT-EXIT: 125
# EXPECT-ERR: bad ecall

        li   a7, 99
        ecall
