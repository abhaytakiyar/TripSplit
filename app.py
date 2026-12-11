import streamlit as st
import pandas as pd
import sqlite3, uuid, hashlib, re, io, os
from datetime import date, datetime
from pathlib import Path

DB_PATH = os.getenv("TRIPSPLIT_DB", "tripsplit.db")
st.set_page_config(page_title="TripSplit", page_icon="🧳", layout="wide")

def db():
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS trips(
          id TEXT PRIMARY KEY, name TEXT NOT NULL, start_date TEXT NOT NULL,
          end_date TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS members(
          id TEXT PRIMARY KEY, trip_id TEXT NOT NULL, name TEXT NOT NULL,
          UNIQUE(trip_id,name)
        );
        CREATE TABLE IF NOT EXISTS uploads(
          id TEXT PRIMARY KEY, trip_id TEXT NOT NULL, member_id TEXT NOT NULL,
          filename TEXT NOT NULL, uploaded_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS expenses(
          id TEXT PRIMARY KEY, trip_id TEXT NOT NULL, payer_id TEXT NOT NULL,
          tx_date TEXT NOT NULL, description TEXT NOT NULL, amount REAL NOT NULL,
          source TEXT NOT NULL, fingerprint TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Review',
          category TEXT DEFAULT 'Uncategorised', notes TEXT DEFAULT ''
        );
        """)
init_db()

def read_statement(upload):
    name = upload.name.lower()
    raw = upload.getvalue()
    if name.endswith(".csv"):
        df = pd.read_csv(io.BytesIO(raw))
    elif name.endswith((".xlsx", ".xls")):
        df = pd.read_excel(io.BytesIO(raw))
    elif name.endswith(".pdf"):
        try:
            import pdfplumber
            rows = []
            with pdfplumber.open(io.BytesIO(raw)) as pdf:
                for page in pdf.pages:
                    table = page.extract_table()
                    if table:
                        rows.extend(table)
            if not rows:
                raise ValueError("No table could be extracted from this PDF. Export it as CSV/Excel or use a text-based bank PDF.")
            df = pd.DataFrame(rows[1:], columns=rows[0])
        except ImportError:
            raise ValueError("PDF support is not installed. Run: pip install pdfplumber")
    else:
        raise ValueError("Unsupported file. Upload PDF, CSV or Excel.")
    df.columns = [str(x).strip().lower() for x in df.columns]
    return df

def find_col(cols, candidates):
    for candidate in candidates:
        for col in cols:
            if candidate in col:
                return col
    return None

def parse_transactions(df, trip_start, trip_end):
    cols = list(df.columns)
    date_col = find_col(cols, ["date", "txn date", "transaction date", "value date"])
    desc_col = find_col(cols, ["description", "narration", "details", "merchant", "remarks", "particular"])
    amount_col = find_col(cols, ["amount", "transaction amount"])
    debit_col = find_col(cols, ["debit", "withdrawal", "paid out"])
    credit_col = find_col(cols, ["credit", "deposit", "paid in"])
    if not date_col or not (amount_col or debit_col):
        raise ValueError("Couldn't identify date and amount columns. Rename columns to Date, Description and Amount (or Debit/Credit).")
    out = []
    for _, row in df.iterrows():
        try:
            dt = pd.to_datetime(row[date_col], dayfirst=True, errors="coerce")
            if pd.isna(dt):
                continue
            txdate = dt.date()
            if not (trip_start <= txdate <= trip_end):
                continue
            if amount_col:
                amount = pd.to_numeric(str(row[amount_col]).replace(",", "").replace("₹","").strip(), errors="coerce")
                if pd.isna(amount) or amount == 0:
                    continue
                # Signed amount formats are respected; only debits become candidate expenses.
                if amount < 0:
                    amount = abs(float(amount))
                elif any(x in " ".join(cols) for x in ["debit", "withdrawal"]):
                    # If separate debit column exists, use it below.
                    pass
            else:
                amount = pd.to_numeric(str(row[debit_col]).replace(",", "").replace("₹","").strip(), errors="coerce")
            if debit_col:
                debit = pd.to_numeric(str(row[debit_col]).replace(",", "").replace("₹","").strip(), errors="coerce")
                if pd.notna(debit) and debit > 0:
                    amount = float(debit)
                elif amount_col and pd.notna(amount) and amount < 0:
                    amount = abs(float(amount))
                else:
                    continue
            if pd.isna(amount) or float(amount) <= 0:
                continue
            desc = str(row[desc_col]).strip() if desc_col else "Statement transaction"
            if desc.lower() in ("nan", "none", ""):
                desc = "Statement transaction"
            out.append({"date": txdate.isoformat(), "description": desc[:250], "amount": round(float(amount),2)})
        except Exception:
            continue
    return out

def fingerprint(tx):
    key = f"{tx['date']}|{round(float(tx['amount']),2)}|{re.sub(r'[^a-z0-9]','',tx['description'].lower())[:35]}"
    return hashlib.sha256(key.encode()).hexdigest()

def money(x):
    return f"₹{x:,.2f}"

st.title("🧳 TripSplit")
st.caption("Turn bank and UPI statements into a shared trip ledger.")

with db() as c:
    trips = c.execute("SELECT * FROM trips ORDER BY created_at DESC").fetchall()

with st.sidebar:
    st.header("Your trips")
    selected_id = st.selectbox("Choose a trip", options=[t["id"] for t in trips],
        format_func=lambda x: next(t["name"] for t in trips if t["id"] == x)) if trips else None
    st.divider()
    st.subheader("Create a trip")
    with st.form("create_trip"):
        trip_name = st.text_input("Trip name", placeholder="Goa Trip")
        start = st.date_input("Start date", value=date.today())
        end = st.date_input("End date", value=date.today())
        create = st.form_submit_button("Create trip", use_container_width=True)
        if create:
            if not trip_name.strip() or end < start:
                st.error("Enter a trip name and a valid date range.")
            else:
                tid = str(uuid.uuid4())
                with db() as c:
                    c.execute("INSERT INTO trips VALUES (?,?,?,?,?)",
                              (tid, trip_name.strip(), start.isoformat(), end.isoformat(), datetime.utcnow().isoformat()))
                st.success("Trip created. Select it from the trip list.")
                st.rerun()

if not selected_id:
    st.info("Create your first trip from the left panel to get started.")
    st.stop()

with db() as c:
    trip = c.execute("SELECT * FROM trips WHERE id=?", (selected_id,)).fetchone()
    members = c.execute("SELECT * FROM members WHERE trip_id=? ORDER BY name", (selected_id,)).fetchall()
    expenses = c.execute("SELECT * FROM expenses WHERE trip_id=? ORDER BY tx_date DESC", (selected_id,)).fetchall()

st.header(trip["name"])
st.write(f"📅 {trip['start_date']} to {trip['end_date']} · {len(members)} members")

tab1, tab2, tab3, tab4 = st.tabs(["👥 Members", "📤 Upload statements", "🧾 Review expenses", "⚖️ Settlement"])

with tab1:
    st.subheader("Trip members")
    with st.form("add_member", clear_on_submit=True):
        new_name = st.text_input("Friend's name")
        add = st.form_submit_button("Add member")
        if add:
            if new_name.strip():
                try:
                    with db() as c:
                        c.execute("INSERT INTO members VALUES (?,?,?)", (str(uuid.uuid4()), selected_id, new_name.strip()))
                    st.success(f"Added {new_name.strip()}")
                    st.rerun()
                except sqlite3.IntegrityError:
                    st.warning("That member is already in this trip.")
            else:
                st.warning("Enter a name.")
    if members:
        st.dataframe(pd.DataFrame([{"Member":m["name"]} for m in members]), use_container_width=True, hide_index=True)
    else:
        st.info("Add everyone who is sharing this trip. Add members before uploading statements.")

with tab2:
    st.subheader("Upload your own statement")
    if not members:
        st.warning("Add trip members first.")
    else:
        member_map = {m["name"]:m["id"] for m in members}
        who = st.selectbox("Who is uploading?", list(member_map.keys()))
        uploads = st.file_uploader("Select bank / UPI statements", type=["pdf","csv","xlsx","xls"], accept_multiple_files=True)
        st.caption("Upload statements exported from your bank or UPI app. Never provide UPI PINs, OTPs or passwords.")
        if st.button("Extract transactions", disabled=not uploads):
            added, duplicates, skipped = 0, 0, 0
            for up in uploads:
                try:
                    frame = read_statement(up)
                    txs = parse_transactions(frame, date.fromisoformat(trip["start_date"]), date.fromisoformat(trip["end_date"]))
                    with db() as c:
                        c.execute("INSERT INTO uploads VALUES (?,?,?,?,?)",
                                  (str(uuid.uuid4()), selected_id, member_map[who], up.name, datetime.utcnow().isoformat()))
                        for tx in txs:
                            fp = fingerprint(tx)
                            exists = c.execute("SELECT id FROM expenses WHERE trip_id=? AND fingerprint=?", (selected_id,fp)).fetchone()
                            if exists:
                                duplicates += 1
                                continue
                            c.execute("""INSERT INTO expenses
                                (id,trip_id,payer_id,tx_date,description,amount,source,fingerprint,status)
                                VALUES (?,?,?,?,?,?,?,?,?)""",
                                (str(uuid.uuid4()), selected_id, member_map[who], tx["date"], tx["description"], tx["amount"], up.name, fp, "Review"))
                            added += 1
                except Exception as e:
                    st.error(f"{up.name}: {e}")
            st.success(f"Imported {added} candidate transactions. Skipped {duplicates} likely duplicates.")
            st.warning("Please review every imported transaction before including it in the split.")
            st.rerun()

with tab3:
    st.subheader("Review extracted transactions")
    with db() as c:
        rows = c.execute("""SELECT e.*,m.name AS payer FROM expenses e JOIN members m ON e.payer_id=m.id
                            WHERE e.trip_id=? ORDER BY e.tx_date DESC""", (selected_id,)).fetchall()
    if not rows:
        st.info("No transactions yet. Upload a statement to begin.")
    else:
        for r in rows:
            with st.container(border=True):
                left, right = st.columns([3,1])
                with left:
                    st.write(f"**{r['description']}**")
                    st.caption(f"{r['tx_date']} · Paid by {r['payer']} · Source: {r['source']}")
                    st.write(money(r["amount"]))
                with right:
                    status = st.selectbox("Decision", ["Review","Shared","Personal","Transfer","Ignore"],
                        index=["Review","Shared","Personal","Transfer","Ignore"].index(r["status"]),
                        key=f"status_{r['id']}")
                    category = st.selectbox("Category", ["Uncategorised","Food","Travel","Hotel","Tickets","Shopping","Other"],
                        index=["Uncategorised","Food","Travel","Hotel","Tickets","Shopping","Other"].index(r["category"] or "Uncategorised"),
                        key=f"cat_{r['id']}")
                    if st.button("Save", key=f"save_{r['id']}"):
                        with db() as c:
                            c.execute("UPDATE expenses SET status=?,category=? WHERE id=?", (status,category,r["id"]))
                        st.rerun()
        st.caption("Only transactions marked Shared are included in settlement. Personal, Transfer and Ignore are excluded.")

with tab4:
    st.subheader("Equal split settlement")
    if len(members) < 2:
        st.info("Add at least two members.")
    else:
        with db() as c:
            shared = c.execute("SELECT payer_id, SUM(amount) AS total FROM expenses WHERE trip_id=? AND status='Shared' GROUP BY payer_id", (selected_id,)).fetchall()
        paid = {m["id"]:0.0 for m in members}
        for row in shared:
            paid[row["payer_id"]] = float(row["total"] or 0)
        total = sum(paid.values())
        share = total / len(members)
        balances = {m["id"]: paid[m["id"]]-share for m in members}
        a,b = st.columns(2)
        a.metric("Approved shared expenses", money(total))
        b.metric("Equal share per person", money(share))
        st.write("**Member balances**")
        summary = []
        for m in members:
            bal = balances[m["id"]]
            summary.append({"Member":m["name"],"Paid":money(paid[m["id"]]),"Share":money(share),
                            "Net": ("Gets back " if bal>0.005 else "Owes ") + money(abs(bal)) if abs(bal)>0.005 else "Settled"})
        st.dataframe(pd.DataFrame(summary), use_container_width=True, hide_index=True)
        creditors = [[k,v] for k,v in balances.items() if v > 0.005]
        debtors = [[k,-v] for k,v in balances.items() if v < -0.005]
        settlements = []
        i=j=0
        while i < len(debtors) and j < len(creditors):
            amount = min(debtors[i][1], creditors[j][1])
            debtor_name = next(m["name"] for m in members if m["id"]==debtors[i][0])
            creditor_name = next(m["name"] for m in members if m["id"]==creditors[j][0])
            settlements.append({"From":debtor_name,"To":creditor_name,"Amount":money(amount)})
            debtors[i][1]-=amount; creditors[j][1]-=amount
            if debtors[i][1] < 0.01: i+=1
            if creditors[j][1] < 0.01: j+=1
        st.write("**Suggested minimum transfers**")
        if settlements:
            st.dataframe(pd.DataFrame(settlements), use_container_width=True, hide_index=True)
        else:
            st.success("Everyone is settled, or no shared expenses have been approved.")
        if st.button("Download approved expenses CSV"):
            with db() as c:
                exp = pd.read_sql_query("""SELECT tx_date,description,amount,category,status FROM expenses
                                           WHERE trip_id=? AND status='Shared' ORDER BY tx_date""", c, params=(selected_id,))
            st.download_button("Download CSV", exp.to_csv(index=False).encode(), "tripsplit_expenses.csv", "text/csv")

st.divider()
st.caption("TripSplit MVP · Review all extracted transactions. Statement formats vary; extraction results are not guaranteed to be complete or correct.")
