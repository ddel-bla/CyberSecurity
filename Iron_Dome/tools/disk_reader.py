#!/usr/bin/env python3
"""Simulate disk read abuse: read a file again and again for some seconds.

    disk_reader.py FILE SECONDS direct   O_DIRECT: every read goes to the disk
    disk_reader.py FILE SECONDS cached   normal reads: served from the page cache
"""
import mmap
import os
import sys
import time

path, seconds, mode = sys.argv[1], float(sys.argv[2]), sys.argv[3]
flags = os.O_RDONLY | (os.O_DIRECT if mode == "direct" else 0)
buf = mmap.mmap(-1, 1 << 20)          # O_DIRECT needs an aligned buffer
end = time.time() + seconds
while time.time() < end:
    fd = os.open(path, flags)
    while os.readv(fd, [buf]) > 0 and time.time() < end:
        pass
    os.close(fd)
