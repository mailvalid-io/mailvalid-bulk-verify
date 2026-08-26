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
python verify_list.py INPUT_CSV [--email-column NAME] [--output PATH]
```

- `--email-column` — defaults to `email`
- `--output` — defaults to `<input>_verified.csv`

### Limits

A single bulk submission accepts up to 10,000 emails (lower on the Free/Starter/Growth plans — check the rate-limit table in the docs for your plan's actual `Max Emails/Bulk`). For larger files, split the CSV and run the script per chunk.

## What to do with the results

- `mv_status == invalid` or `do_not_mail` → delete. These are your hard bounces / high-risk sends.
- `mv_is_catch_all == True` → segment separately, send at low volume, don't mix into your main list.
- `mv_is_disposable == True` → delete, and add [signup-time verification](https://mailvalid.io/use-cases/signup-email-verification) so they stop arriving.
- `mv_is_role_based == True` → fine for transactional mail, weak for cold outbound.

## License

MIT
