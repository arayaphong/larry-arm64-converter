"""Apply the requested G2c purchase-state patch to a new private file."""

import argparse
import os
from pathlib import Path
import re


TARGET = re.compile(rb"([ \t]*)m_GamePurchased = b;(\r\n|\n|\r)?")


def patch(source, out):
    lines = source.read_bytes().splitlines(keepends=True)
    if len(lines) < 230:
        raise ValueError("GameManager.cs has fewer than 230 lines")
    match = TARGET.fullmatch(lines[229])
    if match is None:
        raise ValueError("GameManager.cs line 230 is not the expected purchase assignment")
    lines[229] = match[1] + b"m_GamePurchased = true;" + (match[2] or b"")
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as file:
        file.write(b"".join(lines))
    print(f"G2c patch written to {out}; purchase state is forced to true")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    patch(args.input, args.out)


if __name__ == "__main__":
    main()
