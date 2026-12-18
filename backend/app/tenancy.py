from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.identity import Actor, DB, new_id, now
from app.policies import VISIBLE, membership, workspace

router = APIRouter(tags=["practice management"])


class Name(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=140)


class ClientWorkspace(Name):
    description: str = Field(default="", max_length=1000)


class Role(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["admin", "accountant", "client"]


def audit(db, actor, firm, action, subject, workspace_id=None):
    db.run("""INSERT INTO audit_events(id,firm_id,workspace_id,actor_id,action,subject_id,occurred_at)
              VALUES (?,?,?,?,?,?,?)""", (new_id(), firm, workspace_id, actor, action, subject, now()))


@router.post("/firms", status_code=201)
def create_firm(body: Name, user: Actor, db: DB):
    fid = new_id()
    db.run("INSERT INTO firms(id,name,created_by,created_at) VALUES (?,?,?,?)",
           (fid, body.name, user["id"], now()))
    db.run("INSERT INTO firm_members VALUES (?,?,'owner')", (fid, user["id"]))
    audit(db, user["id"], fid, "firm.created", fid)
    return {"id": fid, "name": body.name, "role": "owner"}


@router.get("/firms")
def firms(user: Actor, db: DB):
    return db.all("""SELECT f.id,f.name,m.role FROM firms f JOIN firm_members m ON m.firm_id=f.id
                     WHERE m.user_id=? ORDER BY f.name,f.id""", (user["id"],))


@router.get("/firms/{fid}/members")
def members(fid: str, user: Actor, db: DB):
    membership(db, user["id"], fid, manage=True)
    return db.all("""SELECT u.id,u.email,m.role FROM firm_members m JOIN users u ON u.id=m.user_id
                     WHERE m.firm_id=? ORDER BY u.email""", (fid,))


def editable(db, actor, fid, uid, new_role=None):
    authority = membership(db, actor, fid, manage=True)
    old = db.one("SELECT role FROM firm_members WHERE firm_id=? AND user_id=?", (fid, uid))
    previous = old["role"] if old else None
    if previous == "owner" or (authority == "admin" and "admin" in (previous, new_role)):
        raise HTTPException(403, "This role cannot be managed by the requesting user")
    return previous


@router.put("/firms/{fid}/members/{uid}")
def set_member(fid: str, uid: str, body: Role, user: Actor, db: DB):
    old = editable(db, user["id"], fid, uid, body.role)
    if not db.one("SELECT id FROM users WHERE id=? AND active=1", (uid,)):
        raise HTTPException(404, "Registered account unavailable")
    if old != body.role:
        # Explicit reassignment is required after a role change.
        db.run("DELETE FROM workspace_members WHERE firm_id=? AND user_id=?", (fid, uid))
        db.run("""INSERT INTO firm_members VALUES (?,?,?) ON CONFLICT(firm_id,user_id)
                  DO UPDATE SET role=excluded.role""", (fid, uid, body.role))
        audit(db, user["id"], fid, "membership."+body.role, uid)
    return {"user_id": uid, "role": body.role}


class Invite(Role):
    email: str = Field(min_length=3, max_length=254)


@router.post("/firms/{fid}/members", status_code=201)
def add_member(fid: str, body: Invite, user: Actor, db: DB):
    """Add an already-registered account to the firm by email (administrators only)."""
    target = db.one("SELECT id FROM users WHERE email=? AND active=1", (body.email.strip().lower(),))
    if not target:
        membership(db, user["id"], fid, manage=True)
        raise HTTPException(404, "Registered account unavailable")
    return set_member(fid, target["id"], Role(role=body.role), user, db)


@router.get("/firms/{fid}/workspaces/{wid}/members")
def workspace_members(fid: str, wid: str, user: Actor, db: DB):
    assignment_scope(db, user["id"], fid, wid)
    return db.all("""SELECT u.id,u.email,m.role FROM workspace_members a JOIN users u ON u.id=a.user_id
                     JOIN firm_members m ON m.firm_id=a.firm_id AND m.user_id=a.user_id
                     WHERE a.firm_id=? AND a.workspace_id=? ORDER BY u.email""", (fid, wid))


@router.delete("/firms/{fid}/members/{uid}", status_code=204)
def remove_member(fid: str, uid: str, user: Actor, db: DB):
    if editable(db, user["id"], fid, uid):
        db.run("DELETE FROM firm_members WHERE firm_id=? AND user_id=?", (fid, uid))
        audit(db, user["id"], fid, "membership.removed", uid)


@router.post("/firms/{fid}/workspaces", status_code=201)
def create_workspace(fid: str, body: ClientWorkspace, user: Actor, db: DB):
    membership(db, user["id"], fid, manage=True)
    wid = new_id()
    db.run("INSERT INTO workspaces(id,firm_id,name,description,created_at) VALUES (?,?,?,?,?)",
           (wid, fid, body.name, body.description, now()))
    audit(db, user["id"], fid, "workspace.created", wid, wid)
    return workspace(db, user["id"], wid)


@router.get("/firms/{fid}/workspaces")
def workspaces(fid: str, user: Actor, db: DB):
    membership(db, user["id"], fid)
    return db.all("SELECT w.*,m.role" + VISIBLE + " AND w.firm_id=? ORDER BY w.name,w.id",
                  (user["id"], fid))


@router.get("/workspaces/{wid}")
def get_workspace(wid: str, user: Actor, db: DB):
    return workspace(db, user["id"], wid)


def assignment_scope(db, actor, fid, wid):
    membership(db, actor, fid, manage=True)
    if not db.one("SELECT id FROM workspaces WHERE firm_id=? AND id=?", (fid, wid)):
        raise HTTPException(404, "Workspace unavailable")


@router.put("/firms/{fid}/workspaces/{wid}/members/{uid}")
def assign(fid: str, wid: str, uid: str, user: Actor, db: DB):
    assignment_scope(db, user["id"], fid, wid)
    target_role = db.one("SELECT role FROM firm_members WHERE firm_id=? AND user_id=?", (fid, uid))
    if not target_role or target_role["role"] not in ("client", "accountant"):
        raise HTTPException(422, "Select an accountant or client in this firm")
    result = db.run("INSERT INTO workspace_members VALUES (?,?,?) ON CONFLICT DO NOTHING",
                    (fid, wid, uid))
    if result.rowcount:
        audit(db, user["id"], fid, "assignment.added", uid, wid)
    return {"user_id": uid, "workspace_id": wid, "role": target_role["role"]}


@router.delete("/firms/{fid}/workspaces/{wid}/members/{uid}", status_code=204)
def unassign(fid: str, wid: str, uid: str, user: Actor, db: DB):
    assignment_scope(db, user["id"], fid, wid)
    result = db.run("DELETE FROM workspace_members WHERE firm_id=? AND workspace_id=? AND user_id=?",
                    (fid, wid, uid))
    if result.rowcount:
        audit(db, user["id"], fid, "assignment.removed", uid, wid)
