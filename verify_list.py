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
DEFAULT_MAX_WAIT_S = 3600
BULK_LIMIT = 100_000  # API max emails per bulk job on paid plans (free plan: 100)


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


def normalize(email: str) -> str:
    """MailValid trims and lowercases addresses, so match results on the same form."""
    return (email or "").strip().lower()


def poll_job(job_id: str, api_key: str, max_wait_s: int) -> dict:
    waited = 0
    while waited < max_wait_s:
        r = requests.get(
            f"{BASE_URL}/verify/bulk/{job_id}",
            headers={"X-API-Key": api_key},
            timeout=60,
        )
        if r.status_code == 429:
            try:
                delay = max(1, int(r.headers.get("Retry-After", "5")))
            except ValueError:
                delay = 5
            time.sleep(delay)
            waited += delay
            continue
        if not r.ok:
            sys.exit(f"Failed to check job {job_id} ({r.status_code}): {r.text[:200]}")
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

    sys.exit(
        f"Bulk job {job_id} is still running after {max_wait_s}s. It keeps running on MailValid's side "
        f"and its credits are still used. Download the results when it finishes:\n"
        f'  curl "{BASE_URL}/verify/bulk/{job_id}/download?format=csv" -H "X-API-Key: $MAILVALID_API_KEY" -o results.csv\n'
        f"or run this script again with a larger --max-wait."
    )


def main():
    parser = argparse.ArgumentParser(description="Bulk-verify emails in a CSV against the MailValid API.")
    parser.add_argument("input_csv", help="Path to the input CSV")
    parser.add_argument("--email-column", default="email", help="Name of the column containing email addresses")
    parser.add_argument("--output", default=None, help="Path for the annotated output CSV")
    parser.add_argument(
        "--max-wait",
        type=int,
        default=DEFAULT_MAX_WAIT_S,
        help=f"Seconds to wait for the job to finish (default {DEFAULT_MAX_WAIT_S})",
    )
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
            f"(the free plan allows 100 — see mailvalid.io/docs/rate-limits). "
            f"Split the file and run this script per chunk."
        )

    emails = [(row[args.email_column] or "").strip() for row in rows]

    print(f"Submitting {len(emails)} addresses...")
    job = submit_job(emails, api_key)
    print(f"Job {job['job_id']} queued, {job['credits_reserved']} credits reserved.")

    completed = poll_job(job["job_id"], api_key, args.max_wait)

    results_by_email = {normalize(r["email"]): r for r in completed.get("results") or []}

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
        result = results_by_email.get(normalize(row[args.email_column]), {})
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

    summary = f"\nDone. {completed.get('valid_count', 0)} valid, {completed.get('invalid_count', 0)} invalid"
    if "credits_used" in completed:
        summary += f", {completed['credits_used']} credits used"
    print(summary + ".")
    print(f"Wrote {output_path}")


if __name__ == "__main__":
    main()
