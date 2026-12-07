# mailvalid-bulk-verify

Verify every email address in a CSV against the [MailValid](https://mailvalid.io) bulk API from the command line — no dashboard upload, no code to write.

Uses the real bulk job flow documented at [mailvalid.io/docs](https://mailvalid.io/docs): submits the whole list in one `POST /verify/bulk` call, polls `GET /verify/bulk/{job_id}` until it's `completed`, then writes the annotated CSV.

## Setup

```bash
pip install -r requirements.txt
export MAILVALID_API_KEY=mv_live_your_key_here
```

## Usage

```bash
python verify_list.py contacts.csv --email-column email
```

Writes `contacts_verified.csv` alongside the input, with these columns appended:

| Column | Meaning |
|---|---|
| `mv_status` | `valid`, `invalid`, `catch_all`, `unknown`, or `do_not_mail` |
| `mv_is_valid` | Boolean — mailbox confirmed |
| `mv_is_disposable` | Temporary/throwaway address |
| `mv_is_role_based` | `info@`, `sales@`, `support@`, etc. |
| `mv_is_catch_all` | Domain accepts all mail — no verifier can confirm this mailbox |
| `mv_is_free_provider` | Gmail, Outlook, Yahoo, etc. |
| `mv_confidence_score` | 0–100 |
| `mv_status_reason` | e.g. `mailbox_confirmed`, `no_mx_records`, `disposable` |

### Options

```
python verify_list.py INPUT_CSV [--email-column NAME] [--output PATH] [--max-wait SECONDS]
```

- `--email-column` — defaults to `email`
- `--output` — defaults to `<input>_verified.csv`
- `--max-wait` — how long to wait for the job, in seconds. Defaults to `3600`. If the job is still running after that, the script prints the job ID and a `curl` command to download the results once it finishes (the job keeps running on MailValid's side)

Addresses are trimmed before they're submitted, and results are matched back to your rows ignoring case and surrounding spaces, the same way MailValid normalizes them.

### Limits

A single bulk submission accepts up to 100,000 emails on any paid plan (MailValid Plus or pay-as-you-go) and 100 on the free plan — see [rate limits](https://mailvalid.io/docs/rate-limits). For larger files, split the CSV and run the script per chunk.

Credits: 1 per `valid`, `invalid`, `catch_all` or `do_not_mail` result. `unknown` results and duplicates within the file are free, and credits never expire.

## What to do with the results

- `mv_status == invalid` or `do_not_mail` → delete. These are your hard bounces / high-risk sends.
- `mv_is_catch_all == True` → segment separately, send at low volume, don't mix into your main list.
- `mv_is_disposable == True` → delete, and add [signup-time verification](https://mailvalid.io/use-cases/signup-email-verification) so they stop arriving.
- `mv_is_role_based == True` → fine for transactional mail, weak for cold outbound.

## License

MIT
