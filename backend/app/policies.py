from fastapi import HTTPException


def membership(db, user_id, firm_id, manage=False):
    # Serialize administrative writes with role changes on the same firm.
    lock = " FOR UPDATE OF f" if manage and not db.sqlite else ""
    row = db.one("""SELECT m.role FROM firms f JOIN firm_members m ON f.id=m.firm_id
                    WHERE f.id=? AND m.user_id=?""" + lock, (firm_id, user_id))
    if row is None:
        raise HTTPException(404, "Firm unavailable")
    if manage and row["role"] not in ("owner", "admin"):
        raise HTTPException(403, "Firm administrator required")
    return row["role"]


VISIBLE = """ FROM workspaces w JOIN firm_members m ON m.firm_id=w.firm_id AND m.user_id=?
              WHERE (m.role IN ('owner','admin') OR EXISTS (
                   SELECT 1 FROM workspace_members a WHERE a.firm_id=w.firm_id
                   AND a.workspace_id=w.id AND a.user_id=m.user_id)) """


def workspace(db, user_id, workspace_id):
    row = db.one("SELECT w.*,m.role" + VISIBLE + " AND w.id=?", (user_id, workspace_id))
    if row is None:
        raise HTTPException(404, "Workspace unavailable")
    return row


def document(db, user_id, document_id, action):
    row = db.one("SELECT d.*,allowed.role FROM documents d JOIN (SELECT w.id,w.firm_id,m.role" + VISIBLE +
                 ") allowed ON allowed.id=d.workspace_id AND allowed.firm_id=d.firm_id WHERE d.id=?",
                 (user_id, document_id))
    if row is None:
        raise HTTPException(404, "Document unavailable")
    allowed = {"citation", "chat"} if row["role"] == "client" else {
        "metadata", "original", "status", "extraction", "export", "retry", "citation", "chat"
    }
    if action not in allowed:
        raise HTTPException(403, "Action unavailable for this role")
    return row
