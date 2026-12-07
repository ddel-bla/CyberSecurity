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

WORKDIR /rev

# The project itself, read by the manual and the checks.
COPY binary/   /rev/binary/
COPY level1/   /rev/level1/
COPY level2/   /rev/level2/
COPY level3/   /rev/level3/
COPY bonus/    /rev/bonus/
COPY tester/   /rev/tester/

RUN chmod +x /rev/binary/level1 /rev/binary/level2 /rev/binary/level3 \
             /rev/bonus/patch.sh /rev/tester/entrypoint.sh

EXPOSE 8000
ENTRYPOINT ["/rev/tester/entrypoint.sh"]
