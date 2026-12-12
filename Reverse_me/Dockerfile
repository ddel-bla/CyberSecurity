FROM debian:bookworm-slim

# Reversing toolbox. gcc-multilib + libc6:i386 are needed to build and run the
# 32-bit level1/level2. Everything the evaluator needs is in the image, so
# nothing has to be installed on the evaluation machine.
RUN dpkg --add-architecture i386 \
 && apt-get update \
 && apt-get install -y --no-install-recommends \
      gdb binutils file gcc gcc-multilib libc6:i386 \
      python3 xxd less ca-certificates \
 && rm -rf /var/lib/apt/lists/*

# The binaries come from outside: run them (and everything else) as an
# unprivileged user, never as root.
RUN useradd --create-home --shell /bin/bash rev

WORKDIR /rev

# The project itself, read by the manual and the checks.
COPY binary/   /rev/binary/
COPY level1/   /rev/level1/
COPY level2/   /rev/level2/
COPY level3/   /rev/level3/
COPY bonus/    /rev/bonus/
COPY tester/   /rev/tester/

# Everything is read-only for "rev" except bonus/patched, where patch.sh writes.
RUN chmod 755 /rev/binary/level1 /rev/binary/level2 /rev/binary/level3 \
              /rev/bonus/patch.sh /rev/tester/entrypoint.sh /rev/tester/bin/* \
 && rm -rf /rev/bonus/patched && install -d -o rev -g rev /rev/bonus/patched

# rev-compare and rev-anykey: the tools behind the manual's checks
ENV PATH=/rev/tester/bin:$PATH

USER rev
EXPOSE 8000
ENTRYPOINT ["/rev/tester/entrypoint.sh"]
