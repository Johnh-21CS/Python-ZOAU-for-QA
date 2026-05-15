#!/usr/bin/env python3
"""
pds_keyword_scan.py
===================
Scan every member of an input PDS for two conditions that must both be
present for a member to qualify for output:

  1. A two-keyword statement where KEYWORD1 appears before KEYWORD2,
     either on the same line or within the following two lines.

  2. A specific program name (PGM=PGMNAME) on any non-comment EXEC
     statement anywhere in the member.

Members satisfying both conditions are written to a separate output PDS
under the same member name.  Members failing either condition are skipped
with a message identifying which condition was not met.  Read and write
errors are tracked separately and reported in the final summary.

Requirements
------------
- z/OS USS with IBM Z Open Automation Utilities (ZOAU) installed
- Python 3.9 or later (IBM Open Enterprise SDK for Python recommended)
- ZOAU_HOME, PYTHONPATH, and LIBPATH set correctly in the environment
- Output PDS must be pre-allocated before running (RECFM=FB, LRECL=80)

Configuration
-------------
Edit the variables in the Configuration block below before running:

  INPUT_PDS      - Fully qualified name of the input PDS
  OUTPUT_PDS     - Fully qualified name of the output PDS
  KEYWORD1_WORDS - Set of accepted spellings for the first keyword
  KEYWORD2_WORDS - Set of accepted spellings for the second keyword
  PGMNAME        - Program name token to search for on EXEC statements

Usage
-----
  python3 pds_keyword_scan.py
"""

import sys
from zoautil_py import datasets

# -- Configuration -------------------------------------------------------------
INPUT_PDS  = "YOUR.INPUT.PDS"          # <-- change this
OUTPUT_PDS = "YOUR.OUTPUT.PDS"         # <-- change this
# ------------------------------------------------------------------------------

# Accepted spellings for each keyword.
# KEYWORD1 must always appear before KEYWORD2 in the member.
KEYWORD1_WORDS = {"KW1", "KEYWORD1"}
KEYWORD2_WORDS = {"KW2", "KEYWORD2"}

# Program name token to search for on EXEC statements (case-insensitive)
PGMNAME = "PGM=PGMNAME"


def get_all_members(pds):
    """Return all member names in the PDS."""
    return datasets.list_members(pds)


def read_member(pds, member):
    """Read a PDS member and return a list of lines."""
    dsn = f"{pds}({member})"
    return datasets.read(dsn).splitlines(keepends=True)


def write_member(pds, member, lines):
    """Write lines to a PDS member, creating or replacing it."""
    dsn = f"{pds}({member})"
    datasets.write(dsn, "".join(lines))


def tokens_in_line(line):
    """
    Return the set of uppercased whitespace-delimited tokens in a line.
    Everything from the first inline comment marker (' *' or '//') onward
    is stripped before tokenising so that comment text cannot accidentally
    match a keyword.
    """
    for marker in ("//", " *"):
        idx = line.find(marker)
        if idx != -1:
            line = line[:idx]
    return set(line.upper().split())


def has_two_keyword_statement(lines):
    """
    Return True if the member contains the two-keyword statement.

    KEYWORD1 must appear on a line before KEYWORD2.  KEYWORD2 may be on
    the same line as KEYWORD1 or on either of the two lines that
    immediately follow it.
    """
    n = len(lines)
    for i, line in enumerate(lines):
        toks = tokens_in_line(line)
        if toks & KEYWORD1_WORDS:
            window = lines[i : min(i + 3, n)]
            combined = set()
            for w in window:
                combined |= tokens_in_line(w)
            if combined & KEYWORD2_WORDS:
                return True
    return False


def has_pgm_statement(lines):
    """
    Return True if any non-comment line contains the target program name.
    Pure JCL comment lines (starting with //*) are skipped.
    The search is case-insensitive.
    """
    for line in lines:
        if line.strip().startswith("//*"):
            continue
        if PGMNAME in line.upper():
            return True
    return False


def main():
    try:
        all_members = get_all_members(INPUT_PDS)
    except Exception as exc:
        print(f"ERROR: Cannot list members of {INPUT_PDS}: {exc}", file=sys.stderr)
        sys.exit(1)

    if not all_members:
        print(f"No members found in {INPUT_PDS}.")
        sys.exit(0)

    print(f"Input PDS  : {INPUT_PDS}")
    print(f"Output PDS : {OUTPUT_PDS}")
    print(f"Members to scan: {len(all_members)}\n")

    written = []
    skipped = []
    errors  = []

    for member in all_members:
        try:
            lines = read_member(INPUT_PDS, member)
        except Exception as exc:
            print(f"  {member}  ERROR reading: {exc}", file=sys.stderr)
            errors.append(member)
            continue

        found_kw  = has_two_keyword_statement(lines)
        found_pgm = has_pgm_statement(lines)

        if found_kw and found_pgm:
            try:
                write_member(OUTPUT_PDS, member, lines)
                written.append(member)
                print(f"  {member}  -> {OUTPUT_PDS}({member})"
                      f"  (KEYWORD1 KEYWORD2 + {PGMNAME} found)")
            except Exception as exc:
                print(f"  {member}  ERROR writing to output PDS: {exc}",
                      file=sys.stderr)
                errors.append(member)
        else:
            reasons = []
            if not found_kw:
                reasons.append("no KEYWORD1 KEYWORD2 statement")
            if not found_pgm:
                reasons.append(f"no {PGMNAME}")
            skipped.append(member)
            print(f"  {member}  (skipped -- {', '.join(reasons)})")

    print(f"\n{'-' * 60}")
    print(f"Members written : {len(written)}")
    for m in written:
        print(f"  {m}")
    print(f"Members skipped : {len(skipped)}")
    if skipped:
        print(f"  {', '.join(skipped)}")
    if errors:
        print(f"Members errored : {len(errors)}")
        print(f"  {', '.join(errors)}")


if __name__ == "__main__":
    main()
