#!/usr/bin/env python3
"""
pds_submit_j_members.py
=======================
Read all members of a PDS whose names begin with 'J', submit each one
as a batch job, and wait for it to complete using the ZOAU Job.wait()
and Job.refresh() API.

For each member the condition code, member name, and JES job number are
written to STDOUT.  If the condition code is greater than zero the
complete job output from all spool DDs is written to a plain text file
in a configurable USS output directory.  Processing continues until all
qualifying members have been handled.

This script differs from pds_job_processor.py in that it does not
perform any string substitution on the member before submission --
it submits each member exactly as it exists in the PDS.

Requirements
------------
- z/OS USS with IBM Z Open Automation Utilities (ZOAU) installed
- Python 3.9 or later (IBM Open Enterprise SDK for Python recommended)
- ZOAU_HOME, PYTHONPATH, and LIBPATH set correctly in the environment

Configuration
-------------
Edit the variables in the Configuration block below before running:

  PDS_NAME   - Fully qualified name of the PDS to process
  OUTPUT_DIR - USS path for spool output files when CC > 0
  MAX_WAIT   - Seconds to wait for a job before timing out (default 3600)

Usage
-----
  python3 pds_submit_j_members.py
"""

import sys
import os
from zoautil_py import datasets
from zoautil_py.jobs import Job, submit

# -- Configuration -------------------------------------------------------------
PDS_NAME   = "YOUR.PDS.NAME"           # <-- change this
OUTPUT_DIR = "/tmp/job_output"         # <-- change this if needed
MAX_WAIT   = 3600                      # seconds before giving up on a job
# ------------------------------------------------------------------------------


def get_j_members(pds):
    """Return all PDS member names that begin with 'J'."""
    all_members = datasets.list_members(pds)
    return [m for m in all_members if m.upper().startswith("J")]


def submit_member(pds, member):
    """
    Submit a PDS member as a batch job.
    Returns a ZOAU Job object.
    """
    dsn = f"{pds}({member})"
    job_id = submit(dsn)
    return Job(job_id)


def wait_for_job(job):
    """
    Block until the job completes using Job.wait().
    Returns True if the job completed within MAX_WAIT seconds,
    False if it timed out.
    """
    try:
        job.wait(timeout=MAX_WAIT)
        return True
    except Exception as exc:
        print(f"  wait() raised an exception: {exc}", file=sys.stderr)
        return False


def get_max_cc(job):
    """
    Refresh the job object and return the condition code as an integer.
    Returns None if the condition code cannot be determined.
    ABENDs and other non-numeric return codes are mapped to 9999.
    """
    try:
        job.refresh()
        rc_str = str(job.return_code).strip().upper()
        if rc_str.startswith("CC"):
            return int(rc_str.split()[-1])
        return 9999
    except Exception:
        return None


def dump_job_output(job, member):
    """
    Write all job spool DDs to a plain text file in OUTPUT_DIR.
    The filename is <member>_<jobid>.txt.
    Returns the full path of the file written.
    """
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    out_path = os.path.join(OUTPUT_DIR, f"{member}_{job.job_id}.txt")

    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(f"Job output for member {member}, job {job.job_id}\n")
        fh.write("=" * 72 + "\n\n")
        try:
            dds = job.list_dds()
            for dd in dds:
                fh.write(f"--- DD: {dd.ddname}  STEPNAME: {dd.stepname} ---\n")
                try:
                    content = job.read_output(dd.stepname, dd.ddname)
                    fh.write(content or "(empty)\n")
                except Exception as exc:
                    fh.write(f"(could not read DD: {exc})\n")
                fh.write("\n")
        except Exception as exc:
            fh.write(f"(could not list DDs: {exc})\n")

    return out_path


def main():
    # Locate all J members
    try:
        members = get_j_members(PDS_NAME)
    except Exception as exc:
        print(f"ERROR: Cannot list members of {PDS_NAME}: {exc}", file=sys.stderr)
        sys.exit(1)

    if not members:
        print(f"No members starting with 'J' found in {PDS_NAME}.")
        sys.exit(0)

    print(f"Found {len(members)} member(s) to submit: {', '.join(members)}\n")

    passed  = []
    failed  = []
    errors  = []

    for member in members:
        print(f"{'-' * 60}")
        print(f"Submitting member: {member}")

        # 1. Submit -- returns a ZOAU Job object
        try:
            job = submit_member(PDS_NAME, member)
        except Exception as exc:
            print(f"  ERROR submitting {member}: {exc}", file=sys.stderr)
            errors.append(member)
            continue

        print(f"  Submitted -> Job ID: {job.job_id}")

        # 2. Wait for completion via Job.wait()
        completed = wait_for_job(job)
        if not completed:
            print(f"  TIMEOUT waiting for {job.job_id} after {MAX_WAIT}s",
                  file=sys.stderr)
            errors.append(member)
            continue

        # 3. Refresh and retrieve condition code
        cc = get_max_cc(job)
        cc_display = str(cc) if cc is not None else "UNKNOWN"

        print(f"  Member: {member}  |  Job: {job.job_id}  |  Condition Code: {cc_display}")

        # 4. Dump full spool output if CC > 0
        if cc is None or cc > 0:
            out_file = dump_job_output(job, member)
            print(f"  CC > 0 -- full output written to: {out_file}")
            failed.append((member, job.job_id, cc_display))
        else:
            passed.append((member, job.job_id))

    # Final summary
    print(f"\n{'-' * 60}")
    print(f"Members passed (CC=0) : {len(passed)}")
    for m, jid in passed:
        print(f"  {m:<8}  Job: {jid}")
    print(f"Members failed (CC>0) : {len(failed)}")
    for m, jid, cc in failed:
        print(f"  {m:<8}  Job: {jid}  CC: {cc}")
    if errors:
        print(f"Members errored       : {len(errors)}")
        for m in errors:
            print(f"  {m}")


if __name__ == "__main__":
    main()
