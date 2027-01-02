#!/usr/bin/env python3
"""Write a deterministic fixture: byte i = (i * 2654435761 + 12345) mod 256.
Usage: make_fixture.py PATH SIZE_BYTES"""
import sys
path, size = sys.argv[1], int(sys.argv[2])
CH = 1 << 20
with open(path, "wb") as f:
    for off in range(0, size, CH):
        n = min(CH, size - off)
        f.write(bytes((((i * 2654435761 + 12345) & 0xFF) for i in range(off, off + n))))
