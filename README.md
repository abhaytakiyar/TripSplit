# TripSplit MVP

A personal-use trip expense app. Friends upload their own bank/UPI statement exports; the app extracts transactions within the trip dates, lets users approve shared expenses, and calculates equal settlements.

## Run locally

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Open the local URL shown by Streamlit.

## Supported inputs

- CSV
- XLSX / XLS
- Text-based PDF statements with extractable tables

For best results, CSV/Excel exports should have columns resembling:
- `Date`
- `Description` or `Narration`
- `Amount`, or a separate `Debit` column

Statement layouts vary by bank and UPI provider. The MVP uses column-name matching and is not yet a universal statement parser. Scanned/image-only PDFs need OCR, which is not included.

## Important MVP limitations

- This starter uses a local SQLite database. It is suitable for local testing, not multi-friend production hosting.
- A public deployment needs a shared persistent database (e.g. Supabase PostgreSQL), authentication, per-user authorization, private object storage, upload limits, and secure file deletion.
- The current demo does not implement invite links or real user authentication.
- Duplicate detection is heuristic. Review flagged or imported records before settling.
- A bank debit and UPI app entry may be recognized as duplicates only when date, amount and description are sufficiently similar. Do not rely on automatic matching alone.
- Transfers, refunds, cash withdrawals and personal purchases must be reviewed.
- Do not upload statements containing data you are not authorized to share. Never provide PINs, OTPs or passwords.

## Free deployment

For a private test, Streamlit Community Cloud can host the app, but its local SQLite filesystem is not a reliable persistent shared database. Do not use this deployment for real statements until the app is migrated to Supabase PostgreSQL and private storage with proper authentication and access controls.

Suggested production direction:
- Streamlit or React frontend
- Supabase Auth + PostgreSQL + private Storage
- Server-side Python parsing
- Row-level security so members only see permitted trip data

See `DEPLOYMENT.md` before deploying.
