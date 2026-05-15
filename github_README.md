# zoau-pds-utilities

A collection of Python utilities for z/OS that use the
[Z Open Automation Utilities (ZOAU)](https://www.ibm.com/docs/en/zoau)
library to automate common PDS member processing tasks.

---

## Requirements

- z/OS USS environment
- IBM Z Open Automation Utilities (ZOAU) installed and on `PYTHONPATH`
- Python 3.9 or later (IBM Open Enterprise SDK for Python recommended)
- Appropriate RACF/security authorisation to read and write the target datasets

---

## Scripts

### 1. `pds_keyword_scan.py`

Scans every member of an input PDS for two conditions that must both be
present for a member to qualify for output:

1. A **two-keyword statement** where the first keyword (`KEYWORD1`) must
   appear before the second keyword (`KEYWORD2`), either on the same line
   or within the following two lines.
2. A specific **program name** (`PGM=PGMNAME`) on any non-comment EXEC
   statement anywhere in the member.

Members satisfying both conditions are written to a separate output PDS
under the same member name.  The final summary distinguishes between
members that were written, intentionally skipped, and those that failed
due to I/O errors.

**Key configuration variables:**

| Variable | Purpose |
|---|---|
| `INPUT_PDS` | Fully qualified name of the input PDS |
| `OUTPUT_PDS` | Fully qualified name of the output PDS (must already exist) |
| `KEYWORD1_WORDS` | Set of accepted forms for the first keyword |
| `KEYWORD2_WORDS` | Set of accepted forms for the second keyword |
| `PGMNAME` | Program name string to search for on EXEC statements |

**Usage:**
```sh
python3 pds_keyword_scan.py
```

---

### 2. `pds_prepend_header.py`

Reads every member of an input PDS and builds a new version of each
member by prepending a five-line JCL job card header and appending a
single delimiter record at the bottom.  The job name in the header is
constructed from a configurable prefix combined with a zero-padded
three-digit sequence number that increments for each member processed.
The second header line is a JCL comment containing the original member
name for traceability.

All output records are fixed at exactly **80 bytes**, space-padded as
required, with no newline characters in the data -- consistent with z/OS
fixed-block dataset conventions.  Each output member is written to the
output PDS under a generated name of the form `JOBxxx` where `xxx`
matches the sequence number used in its job card.

**Key configuration variables:**

| Variable | Purpose |
|---|---|
| `INPUT_PDS` | Fully qualified name of the input PDS |
| `OUTPUT_PDS` | Fully qualified name of the output PDS (must already exist) |
| `JOB_PREFIX` | Prefix for the job name (max 5 chars to allow 3-digit suffix) |
| `PROCLIB` | Fully qualified name of the JCLLIB procedure library |
| `PROC_NAME` | Name of the procedure to execute in each job |
| `JOB_ACCT` | Job accounting field |
| `JOB_PGMR` | Programmer name field |
| `JOB_CLASS` | Job class |
| `JOB_MSGCLS` | Message class |
| `START_SEQ` | Starting sequence number (default 1) |
| `DELIMITER` | DD DATA delimiter string (default ZZ) |

**Usage:**
```sh
python3 pds_prepend_header.py
```

---

### 3. `pds_submit_j_members.py`

Reads all members of a PDS whose names begin with **J** and submits each
one as a batch job without modification.  Waits for each job to complete
using the ZOAU Job.wait() and Job.refresh() API, then writes the condition
code, member name, and JES job number to STDOUT.  If the condition code is
greater than zero the complete job output from all spool DDs is written to
a plain text file in a configurable USS directory.  A final summary lists
all jobs that passed with CC=0 separately from those that failed.

**Key configuration variables:**

| Variable | Purpose |
|---|---|
| `PDS_NAME` | Fully qualified name of the PDS to process |
| `OUTPUT_DIR` | USS path where spool output files are written when CC > 0 |
| `MAX_WAIT` | Maximum seconds to wait for a job before timing out |

**Usage:**
```sh
python3 pds_submit_j_members.py
```

---

## Environment Setup

All three scripts require `ZOAU_HOME`, `PYTHONPATH`, and `LIBPATH` to be
set correctly before running.  A typical USS environment setup:

```sh
export ZOAU_HOME=/usr/lpp/IBM/zoautil
export PYTHONPATH=${ZOAU_HOME}/lib
export LIBPATH=${ZOAU_HOME}/lib:${LIBPATH}
export PATH=${ZOAU_HOME}/bin:${PATH}
```

The target output PDS must be **pre-allocated** with appropriate DCB
attributes before running any script.  For JCL members use RECFM=FB,
LRECL=80.  ZOAU does not allocate datasets automatically.

These scripts have been tested on z/OS 2.5 with ZOAU 1.3.

---

## License

MIT License -- free to use, modify, and distribute with attribution.
