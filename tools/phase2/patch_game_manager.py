"""Apply the requested G2c purchase-state patch in place."""

import argparse
from pathlib import Path
import re


TARGET = re.compile(rb"([ \t]*)m_GamePurchased = b;(\r\n|\n|\r)?")


def patch(source):
    with source.open("r+b") as file:
        lines = file.read().splitlines(keepends=True)
        if len(lines) < 230:
            raise ValueError("GameManager.cs has fewer than 230 lines")
        match = TARGET.fullmatch(lines[229])
        if match is None:
            raise ValueError("GameManager.cs line 230 is not the expected purchase assignment")
        lines[229] = match[1] + b"m_GamePurchased = true;" + (match[2] or b"")
        file.seek(0)
        file.write(b"".join(lines))
        file.truncate()
    print(f"G2c patch applied to {source}; purchase state is forced to true")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    args = parser.parse_args()
    patch(args.input)


if __name__ == "__main__":
    main()
