#!/usr/bin/env python3
"""
pds_prepend_header.py
=====================
Read every member of an input PDS and build a new version of each member
by prepending a five-line JCL job card header and appending a single
delimiter record at the bottom.

The job name in the header is built from a configurable prefix combined
with a zero-padded three-digit sequence number that increments by one for
each member successfully processed.  The second line of the header is a
JCL comment containing the original source member name for traceability.

All output records are written as fixed 80-byte records, space-padded as
required, with no newline characters in the data -- consistent with z/OS
fixed-block (RECFM=FB, LRECL=80) dataset conventions.

Each output member is written to the output PDS under a generated name of
the form JOBxxx where xxx is the same zero-padded sequence number used in
that member's job card.

Requirements
------------
- z/OS USS with IBM Z Open Automation Utilities (ZOAU) installed
- Python 3.9 or later (IBM Open Enterprise SDK for Python recommended)
- ZOAU_HOME, PYTHONPATH, and LIBPATH set correctly in the environment
- Output PDS must be pre-allocated before running (RECFM=FB, LRECL=80)

Configuration
-------------
Edit the variables in the Configuration block below before running:

  INPUT_PDS   - Fully qualified name of the input PDS
  OUTPUT_PDS  - Fully qualified name of the output PDS
  JOB_PREFIX  - Job name prefix, maximum 5 characters (3-digit suffix appended)
  PROCLIB     - Fully qualified dataset name for the JCLLIB ORDER statement
  PROC_NAME   - Procedure name for the EXEC statement
  JOB_ACCT    - Job card accounting information
  JOB_PGMR    - Job card programmer name
  JOB_CLASS   - Job class
  JOB_MSGCLS  - Message class
  START_SEQ   - Starting sequence number (default 1)
  DELIMITER   - DD DATA DLM delimiter (default ZZ)

Usage
-----
  python3 pds_prepend_header.py
"""

import sys
from zoautil_py import datasets

# -- Configuration -------------------------------------------------------------
INPUT_PDS   = "YOUR.INPUT.PDS"         # <-- change this
OUTPUT_PDS  = "YOUR.OUTPUT.PDS"        # <-- change this
JOB_PREFIX  = "USERJOB"               # job name prefix, max 5 chars for 3-digit suffix
PROCLIB     = "YOUR.PROCLIB"          # <-- change this
PROC_NAME   = "YOURPROC"             # <-- change this
JOB_ACCT    = "ACCT"                 # <-- change this
JOB_PGMR    = "PROGRAMMER"           # <-- change this
JOB_CLASS   = "A"                    # <-- change this
JOB_MSGCLS  = "X"                    # <-- change this
START_SEQ   = 1                       # starting sequence number
LRECL       = 80                      # fixed record length
DELIMITER   = "ZZ"                    # DD DATA delimiter
# ------------------------------------------------------------------------------

# JCL header template lines.
# Substitution tokens are replaced at runtime by build_header().
#   {prefix}  - JOB_PREFIX
#   {seq3}    - zero-padded 3-digit sequence number e.g. 001
#   {acct}    - JOB_ACCT
#   {pgmr}    - JOB_PGMR
#   {cls}     - JOB_CLASS
#   {mcls}    - JOB_MSGCLS
#   {member}  - source member name, left-justified in 8 characters
#   {proclib} - PROCLIB
#   {proc}    - PROC_NAME
#   {delim}   - DELIMITER
#
# No newlines or padding in this list -- pad_record() handles that.
# Job name occupies columns 3-10 (8 chars): prefix (5) + seq3 (3) = 8 exactly.
JCL_HEADER_LINES = [
    "//{prefix}{seq3} JOB ({acct}),'{pgmr}',CLASS={cls},NOTIFY=&SYSUID,MSGCLASS={mcls}",
    "//*  {member:<8}",
    "//         JCLLIB ORDER={proclib}",
    "//STEP1    EXEC {proc}",
    "//INDD     DD DATA,DLM={delim}",
]


def pad_record(text):
    """
    Truncate or space-pad text to exactly LRECL characters.
    No newline is added -- z/OS fixed-block datasets do not use
    newline characters as record delimiters.
    """
    return text[:LRECL].ljust(LRECL)


def get_all_members(pds):
    """Return all member names in the PDS."""
    return datasets.list_members(pds)


def read_member(pds, member):
    """
    Read a PDS member and return a list of 80-byte records.
    ZOAU returns member content as a single string.  splitlines()
    recovers individual records and pad_record() normalises each
    one to exactly LRECL bytes, stripping any trailing whitespace
    or line-ending characters ZOAU may have introduced.
    """
    dsn = f"{pds}({member})"
    raw = datasets.read(dsn)
    return [pad_record(line) for line in raw.splitlines()]


def write_member(pds, member, records):
    """
    Write a list of 80-byte records to a PDS member.
    Records are joined with '\\n' as the record-boundary token that
    ZOAU's datasets.write() requires.  ZOAU strips these before
    writing to the z/OS fixed-block dataset so no newline character
    ever reaches the DASD record.
    """
    dsn = f"{pds}({member})"
    datasets.write(dsn, "\n".join(records))


def build_header(member, seq):
    """
    Return the five header lines as a list of padded 80-byte records
    with all substitution tokens replaced.
    """
    seq3 = f"{seq:03d}"
    records = []
    for template in JCL_HEADER_LINES:
        text = template.format(
            prefix  = JOB_PREFIX,
            seq3    = seq3,
            acct    = JOB_ACCT,
            pgmr    = JOB_PGMR,
            cls     = JOB_CLASS,
            mcls    = JOB_MSGCLS,
            member  = member.upper(),
            proclib = PROCLIB,
            proc    = PROC_NAME,
            delim   = DELIMITER,
        )
        records.append(pad_record(text))
    return records


def make_output_name(seq):
    """
    Return the output member name JOBxxx for the given sequence number.
    JOB + 3 digits = 6 characters, well within the 8-character PDS limit.
    Extends naturally to JOB1000 (7 chars) and JOB99999 (8 chars).
    """
    return f"JOB{seq:03d}"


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
    print(f"Members to process: {len(all_members)}\n")

    written = []
    errors  = []
    seq     = START_SEQ

    for member in all_members:
        try:
            original_records = read_member(INPUT_PDS, member)
        except Exception as exc:
            print(f"  {member}  ERROR reading: {exc}", file=sys.stderr)
            errors.append(member)
            continue

        combined_records = (build_header(member, seq)
                            + original_records
                            + [pad_record(DELIMITER)])

        out_name = make_output_name(seq)

        try:
            write_member(OUTPUT_PDS, out_name, combined_records)
            written.append((member, out_name, seq))
            print(f"  {member:<8}  ->  {OUTPUT_PDS}({out_name})"
                  f"  jobname={JOB_PREFIX}{seq:03d}")
            seq += 1
        except Exception as exc:
            print(f"  {member}  ERROR writing {out_name}: {exc}", file=sys.stderr)
            errors.append(member)

    print(f"\n{'-' * 60}")
    print(f"Members written : {len(written)}")
    for src, dst, s in written:
        print(f"  {src:<8}  ->  {dst}  ({JOB_PREFIX}{s:03d})")
    if errors:
        print(f"Members errored : {len(errors)}")
        for m in errors:
            print(f"  {m}")


if __name__ == "__main__":
    main()
