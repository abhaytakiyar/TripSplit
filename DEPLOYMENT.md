# Deployment plan

## Prototype only: Streamlit Community Cloud

1. Push this project to a private GitHub repository.
2. Sign in to Streamlit Community Cloud.
3. Create an app and select `app.py`.
4. Deploy.

This is for synthetic/sample data only. The included SQLite database is local to the running instance and may not persist reliably across restarts or replicas. Do not upload real bank statements to this prototype.

## Before real multi-user use

Implement these items first:

1. Supabase Auth; each friend signs in.
2. Supabase PostgreSQL tables with Row Level Security.
3. Private Supabase Storage buckets; short-lived signed upload URLs.
4. Server-side statement processing; do not expose service-role keys to the browser.
5. Authorization checks for trip membership and every file/expense operation.
6. File size/type limits, malware scanning where feasible, and automatic raw-file deletion.
7. Audit logs for transaction approval and edits.
8. Backups, retention controls, and a process to delete a user's data.

Free tiers can change and have quotas, inactivity and storage limits. Check provider pricing before production deployment.
