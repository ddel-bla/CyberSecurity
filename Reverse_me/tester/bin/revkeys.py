"""Keys shared by rev-compare, rev-wrong and rev-anykey.

VALID: keys the original binary accepts, besides LEVEL/password. They come
from the algorithm (only a faithful re-implementation accepts them too).
WRONG: keys the original binary refuses. Near misses and wrong prefixes,
plus some garbage: each one must be refused, by the original and by source.c.
"""
import os
import subprocess

ROOT = "/rev"
TIMEOUT = 10

VALID = {
    "level1": [],
    "level2": [
        "00357108097098101114101",     # (char)357 = 357 - 256 = 101 = 'e'
        "00101108+97098101114101",     # atoi() accepts a sign: "+97" = 97
        "00101108097098101114101999",  # %23s: what follows is never read
    ],
    "level3": [
        "42298298298298298298298",     # 298 - 256 = 42 = '*'
        "42+42+42+42+42+42+42+42",     # atoi("+42") = 42
        "42042042042042042042042999",  # %23s: what follows is never read
    ],
}

COMMON_WRONG = ["wrong_123", "", "0", "A" * 40]
WRONG = {
    "level1": [
        "__stack_check_",              # strcmp, not a prefix match
        "__stack_chec",                # one character short
        "__STACK_CHECK",               # case matters
        "42",
    ] + COMMON_WRONG,
    "level2": [
        "00101108097098101114100",     # last group wrong: "delaberd"
        "01101108097098101114101",     # input[1] must be '0'
        "10101108097098101114101",     # input[0] must be '0'
        "00",                          # prefix only: key stays "d"
        "42",
    ] + COMMON_WRONG,
    "level3": [
        "42042042042042042042043",     # last group wrong: strcmp returns 1
        "24042042042042042042042",     # wrong prefix
        "42",                          # prefix only: key stays "*"
        "00",
    ] + COMMON_WRONG,
}

# What the original prints on a refusal: level1 returns 0, the others exit(1)
REFUSED_EXIT = {"level1": 0, "level2": 1, "level3": 1}


def password(level):
    with open(os.path.join(ROOT, level, "password")) as f:
        return f.read().rstrip("\n")


def run(path, text):
    """Feed one line, return (everything printed, exit code)."""
    try:
        p = subprocess.run([os.path.abspath(path)], input=(text + "\n").encode(),
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=TIMEOUT)
        return p.stdout.decode(errors="replace"), p.returncode
    except subprocess.TimeoutExpired:
        return "(timeout)", -1


def show(out, code):
    shown = out.replace("Please enter key: ", "").strip().replace("\n", " | ")
    return "%s (exit %d)" % (shown or "-", code)
