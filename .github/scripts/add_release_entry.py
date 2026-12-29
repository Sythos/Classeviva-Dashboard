#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# MIT License
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

"""Add one changelog entry to the description of a published release.

Usage: add_release_entry.py RELEASE_JSON NOTES FIRST_LINE

The command prints the new description. The new description keeps all the old
text. The command prints nothing if the description already has the entry.
The entry goes after the entry that comes before it in the changelog.
"""

import json
import pathlib
import sys


def _entries(lines):
    """Return [start, end, text] for each "- " line with its indented lines."""
    entries = []
    for index, line in enumerate(lines):
        text = line.rstrip("\r\n")
        if text.startswith("- "):
            entries.append([index, index + 1, [text]])
        elif entries and entries[-1][1] == index and text.startswith("  "):
            entries[-1][1] = index + 1
            entries[-1][2].append(text)
    return entries


def add_entry(body, notes, first_line):
    """Return the new description, or None if no change is necessary."""
    source = [text for _, _, text in _entries(notes.splitlines(keepends=True))]
    found = [index for index, text in enumerate(source) if text[0] == first_line]
    if len(found) != 1 or found[0] == 0:
        raise ValueError("The notes must have the entry once, after another entry")
    entry, previous = source[found[0]], source[found[0] - 1]

    lines = body.splitlines(keepends=True)
    current = _entries(lines)
    if any(text == entry for _, _, text in current):
        return None
    if any(text[0] == first_line for _, _, text in current):
        raise ValueError("The description has a different text for this entry")
    ends = [end for _, end, text in current if text == previous]
    if len(ends) != 1:
        raise ValueError("The description must have the entry before it once")

    end = ends[0]
    newline = "\r\n" if lines[end - 1].endswith("\r\n") else "\n"
    if not lines[end - 1].endswith("\n"):
        lines[end - 1] += newline
    lines[end:end] = [text + newline for text in entry]
    return "".join(lines)


def main(release, notes, first_line):
    body = json.loads(pathlib.Path(release).read_text(encoding="utf-8"))["body"]
    try:
        new = add_entry(
            body or "", pathlib.Path(notes).read_text(encoding="utf-8"), first_line
        )
    except ValueError as error:
        sys.exit(str(error))
    if new is not None:
        # Binary output keeps the line ends of the description.
        sys.stdout.buffer.write(new.encode("utf-8"))


if __name__ == "__main__":
    main(*sys.argv[1:])
