"""Create demonstration firms, client workspaces and accounts.

Passwords come from DEMO_PASSWORD when set (so a hosted demo has known credentials), otherwise a random
password per account is generated and printed once to the operator. Running it twice is a no-op.
"""
import os
import secrets

from app.core.config import get_settings
from app.db import migrate, transaction
from app.identity import new_id, now, password_hash

ACCOUNTS = {
    "owner": "owner@northbridge.demo",            # Northbridge Accounting owner
    "accountant": "accountant@northbridge.demo",  # assigned to Juniper Transit and Meridian Venue Works
    "client": "client@juniper.demo",              # client user for Juniper Transit only
    "other-owner": "owner@southgate.demo",        # a second, fully isolated firm
}
FIRMS = [
    ("Northbridge Accounting", "owner", [
        ("Juniper Transit", "Steel, timber and footwear invoices", ["accountant", "client"]),
        ("Meridian Venue Works", "Distributor invoice, credit note, registration, GST register", ["accountant"]),
        ("Cedar Fulfilment", "Service notice, 24-page agreement, handwritten receiving log", []),
        ("OCR and Recovery", "Scans, rotated image and a damaged PDF", []),
    ]),
    ("Southgate Partners", "other-owner", [("Pine Works", "Isolation check: invisible to Northbridge", [])]),
]


def seed():
    if get_settings().app_env not in ("development", "demo"):
        raise RuntimeError("Demo accounts require APP_ENV=development or demo")
    migrate()
    shared = os.getenv("DEMO_PASSWORD", "")
    if shared and len(shared) < 12:
        raise RuntimeError("DEMO_PASSWORD must be at least 12 characters")
    created = []
    with transaction() as db:
        if db.one("SELECT id FROM users WHERE email=?", (ACCOUNTS["owner"],)):
            return []
        ids = {}
        for label, email in ACCOUNTS.items():
            password = shared or secrets.token_urlsafe(16)
            ids[label] = new_id()
            db.run("INSERT INTO users(id,email,password_hash,created_at) VALUES (?,?,?,?)",
                   (ids[label], email, password_hash(password), now()))
            created.append((email, password))
        for firm_name, owner, clients in FIRMS:
            fid = new_id()
            db.run("INSERT INTO firms VALUES (?,?,?,?)", (fid, firm_name, ids[owner], now()))
            db.run("INSERT INTO firm_members VALUES (?,?,'owner')", (fid, ids[owner]))
            if owner == "owner":
                db.run("INSERT INTO firm_members VALUES (?,?,'accountant')", (fid, ids["accountant"]))
                db.run("INSERT INTO firm_members VALUES (?,?,'client')", (fid, ids["client"]))
            for name, description, assigned in clients:
                wid = new_id()
                db.run("INSERT INTO workspaces(id,firm_id,name,description,created_at) VALUES (?,?,?,?,?)",
                       (wid, fid, name, description, now()))
                for label in assigned:
                    db.run("INSERT INTO workspace_members VALUES (?,?,?)", (fid, wid, ids[label]))
    return created


if __name__ == "__main__":
    accounts = seed()
    if not accounts:
        print("Demo data already present; nothing changed.")
    for email, password in accounts:
        print(email, "(password from DEMO_PASSWORD)" if os.getenv("DEMO_PASSWORD") else password)
