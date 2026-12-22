"""Apply the requested G2c purchase-state patch in place."""

import argparse
from pathlib import Path
import re


TARGETS = (
    (86, re.compile(rb"([ \t]*)private bool m_GamePurchased(?: = (true))?;(\r\n|\n|\r)?"),
     b"private bool m_GamePurchased = true;"),
    (230, re.compile(rb"([ \t]*)m_GamePurchased = (b|true);(\r\n|\n|\r)?"),
     b"m_GamePurchased = true;"),
)


def patch(source):
    with source.open("r+b") as file:
        lines = file.read().splitlines(keepends=True)
        if len(lines) < 230:
            raise ValueError("GameManager.cs has fewer than 230 lines")
        changes = 0
        for line_number, pattern, replacement in TARGETS:
            match = pattern.fullmatch(lines[line_number - 1])
            if match is None:
                raise ValueError(f"GameManager.cs line {line_number} is not the expected purchase statement")
            if match[2] != b"true":
                lines[line_number - 1] = match[1] + replacement + (match[3] or b"")
                changes += 1
        if not changes:
            raise ValueError("GameManager.cs is already patched on lines 86 and 230")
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
