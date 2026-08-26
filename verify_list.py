#!/usr/bin/env python3
"""
Verify every email address in a CSV using the MailValid bulk API.

Submits the list as a single bulk job (POST /verify/bulk), polls
GET /verify/bulk/{job_id} until it completes, then writes an annotated CSV.

Usage:
    python verify_list.py contacts.csv --email-column email --output contacts_verified.csv

Requires MAILVALID_API_KEY (format mv_live_...) in the environment.
"""

import argparse
import csv
import os
import sys
import time

import requests

BASE_URL = "https://mailvalid.io/api/v1"
POLL_INTERVAL_S = 3
MAX_WAIT_S = 600
BULK_LIMIT = 10_000  # matches the API's max emails per bulk submission


def submit_job(emails: list[str], api_key: str) -> dict:
    r = requests.post(
        f"{BASE_URL}/verify/bulk",
        headers={"X-API-Key": api_key},
        json={"emails": emails},
        timeout=30,
    )
    if not r.ok:
        detail = r.json().get("detail", r.text) if r.headers.get("content-type", "").startswith("application/json") else r.text
        sys.exit(f"Failed to submit bulk job ({r.status_code}): {detail}")
    return r.json()


def poll_job(job_id: str, api_key: str) -> dict:
    waited = 0
    while waited < MAX_WAIT_S:
        r = requests.get(
            f"{BASE_URL}/verify/bulk/{job_id}",
            headers={"X-API-Key": api_key},
            timeout=15,
        )
        r.raise_for_status()
        job = r.json()

        if job["status"] == "completed":
            return job
        if job["status"] in ("failed", "cancelled"):
            sys.exit(f"Bulk job {job_id} ended with status '{job['status']}'.")

        processed = job.get("processed_emails", 0)
        total = job.get("total_emails", "?")
        print(f"  processing... {processed}/{total}")
        time.sleep(POLL_INTERVAL_S)
        waited += POLL_INTERVAL_S

    sys.exit(f"Bulk job {job_id} did not complete within {MAX_WAIT_S}s.")


def main():
    parser = argparse.ArgumentParser(description="Bulk-verify emails in a CSV against the MailValid API.")
    parser.add_argument("input_csv", help="Path to the input CSV")
    parser.add_argument("--email-column", default="email", help="Name of the column containing email addresses")
    parser.add_argument("--output", default=None, help="Path for the annotated output CSV")
    args = parser.parse_args()

    api_key = os.environ.get("MAILVALID_API_KEY")
    if not api_key:
        sys.exit("Set MAILVALID_API_KEY (format mv_live_...) in your environment first.")

    output_path = args.output or args.input_csv.rsplit(".", 1)[0] + "_verified.csv"

    with open(args.input_csv, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if args.email_column not in reader.fieldnames:
            sys.exit(f"Column '{args.email_column}' not found. Columns present: {reader.fieldnames}")
        rows = list(reader)

    if not rows:
        sys.exit("Input CSV has no rows.")
    if len(rows) > BULK_LIMIT:
        sys.exit(
            f"{len(rows)} rows exceeds the {BULK_LIMIT}-email bulk limit "
            f"(your plan's actual limit may be lower — see the rate limits in mailvalid.io/docs). "
            f"Split the file and run this script per chunk."
        )

    emails = [row[args.email_column] for row in rows]

    print(f"Submitting {len(emails)} addresses...")
    job = submit_job(emails, api_key)
    print(f"Job {job['job_id']} queued, {job['credits_reserved']} credits reserved.")

    completed = poll_job(job["job_id"], api_key)

    results_by_email = {r["email"]: r for r in completed.get("results", [])}

    extra_fields = [
        "mv_status",
        "mv_is_valid",
        "mv_is_disposable",
        "mv_is_role_based",
        "mv_is_catch_all",
        "mv_is_free_provider",
        "mv_confidence_score",
        "mv_status_reason",
    ]
    fieldnames = list(rows[0].keys()) + extra_fields

    for row in rows:
        result = results_by_email.get(row[args.email_column], {})
        row["mv_status"] = result.get("status", "unknown")
        row["mv_is_valid"] = result.get("is_valid", False)
        row["mv_is_disposable"] = result.get("is_disposable", False)
        row["mv_is_role_based"] = result.get("is_role_based", False)
        row["mv_is_catch_all"] = result.get("is_catch_all", False)
        row["mv_is_free_provider"] = result.get("is_free_provider", False)
        row["mv_confidence_score"] = result.get("confidence_score", "")
        row["mv_status_reason"] = result.get("status_reason", "")

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(
        f"\nDone. {completed.get('valid_count', 0)} valid, "
        f"{completed.get('invalid_count', 0)} invalid, "
        f"{completed.get('credits_used', 0)} credits used."
    )
    print(f"Wrote {output_path}")


if __name__ == "__main__":
    main()
