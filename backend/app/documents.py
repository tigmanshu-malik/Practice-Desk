import json
import sqlite3
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser
from python_multipart.exceptions import MultipartParseError

from app import originals
from app.core.config import get_settings
from app.db import transaction
from app.identity import Actor, Bearer, DB, actor, new_id, now
from app.policies import document, workspace
from app.tenancy import audit
from app.uploads import inspect_file

router = APIRouter(tags=["documents"])
SUMMARY = ("id", "workspace_id", "filename", "mime_type", "size_bytes", "page_count", "status", "created_at")
JOB_FIELDS = "id,generation,stage,status,attempts,error_code,updated_at"
MULTIPART = {"requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
    "type": "object", "required": ["files"], "properties": {
        "files": {"type": "array", "items": {"type": "string", "format": "binary"}}}}}}}}

try:
    import psycopg
except ImportError:
    DB_ERRORS = (sqlite3.DatabaseError,)
else:
    DB_ERRORS = (sqlite3.DatabaseError, psycopg.Error)

STORAGE_ERRORS = (*DB_ERRORS, OSError)


class BatchTooLarge(MultiPartException):
    pass


class BatchParser(MultiPartParser):
    complete = False

    def on_end(self):
        self.complete = True
        super().on_end()


async def parse_batch(request, settings):
    if request.headers.get("content-type", "").split(";")[0].lower() != "multipart/form-data":
        raise HTTPException(415, "Send multipart/form-data with one or more files fields")

    async def bounded_stream():
        total = 0
        async for chunk in request.stream():
            total += len(chunk)
            if total > settings.max_request_bytes:
                raise BatchTooLarge("Batch exceeds the configured request size")
            yield chunk

    parser = BatchParser(request.headers, bounded_stream(), max_files=settings.max_batch_files, max_fields=0)
    try:
        form = await parser.parse()
        if not parser.complete:
            raise MultiPartException("Incomplete multipart upload")
        return form
    except BaseException as exc:
        # Also close partially parsed files on disconnect with older Starlette releases.
        for file in parser._files_to_close_on_error:
            file.close()
        if isinstance(exc, BatchTooLarge):
            raise HTTPException(413, exc.message) from exc
        if isinstance(exc, (MultiPartException, MultipartParseError, ValueError)):
            raise HTTPException(422, getattr(exc, "message", "Invalid multipart upload")) from exc
        raise


def check_upload(credentials, wid):
    with transaction() as db:
        workspace(db, actor(db, credentials)["id"], wid)


def enqueue(db, doc, generation):
    jid, stamp = new_id(), now()
    db.run("""INSERT INTO processing_jobs(id,document_id,firm_id,workspace_id,generation,
              stage,status,created_at,updated_at) VALUES (?,?,?,?,?,'extraction','queued',?,?)""",
           (jid, doc["id"], doc["firm_id"], doc["workspace_id"], generation, stamp, stamp))
    if not db.sqlite:
        db.run("SELECT pg_notify('practice_jobs', ?)", (jid,))
    return jid


def latest_job(db, did):
    return db.one(f"SELECT {JOB_FIELDS} FROM processing_jobs WHERE document_id=? ORDER BY generation DESC LIMIT 1",
                  (did,))


def store_batch(credentials, wid, parts, settings):
    files = [inspect_file(part, settings) for part in parts]
    try:
        with transaction() as db:
            uid = actor(db, credentials)["id"]
            space = workspace(db, uid, wid)
            if not db.sqlite:
                # Membership changes lock the firm. Quota and identity changes lock the workspace.
                db.run("SELECT id FROM firms WHERE id=? FOR SHARE", (space["firm_id"],))
                db.run("SELECT id FROM workspaces WHERE id=? FOR UPDATE", (wid,))
                space = workspace(db, uid, wid)
            fid = space["firm_id"]
            count = db.one("SELECT count(*) AS n FROM documents WHERE firm_id=? AND workspace_id=?", (fid, wid))["n"]
            received = []
            for file in files:
                existing = db.one("SELECT id,status FROM documents WHERE firm_id=? AND workspace_id=? AND sha256=?",
                                  (fid, wid, file.sha256))
                if existing:
                    job = latest_job(db, existing["id"])
                    received.append({"document_id": existing["id"], "job_id": job["id"] if job else None,
                                     "status": existing["status"], "duplicate": True})
                    continue
                if count >= settings.max_workspace_documents:
                    raise HTTPException(409, "Workspace document limit reached")
                did = new_id()
                db.run("""INSERT INTO documents(id,firm_id,workspace_id,filename,mime_type,sha256,
                          storage_key,size_bytes,page_count,created_by,created_at,status)
                          VALUES (?,?,?,?,?,?,?,?,?,?,?,'queued')""",
                       (did, fid, wid, file.filename, file.mime, file.sha256, did, file.size, file.pages, uid, now()))
                originals.put(db, did, file.file)
                jid = enqueue(db, {"id": did, "firm_id": fid, "workspace_id": wid}, 1)
                audit(db, uid, fid, "document.uploaded", did, wid)
                count += 1
                received.append({"document_id": did, "job_id": jid, "status": "queued", "duplicate": False})
        return {"items": received}
    except STORAGE_ERRORS as exc:
        raise HTTPException(503, "Upload could not be confirmed. Retry the same files.") from exc


@router.post("/workspaces/{wid}/documents", status_code=202, openapi_extra=MULTIPART)
async def upload(wid: str, request: Request, credentials: Bearer):
    settings = get_settings()
    await run_in_threadpool(check_upload, credentials, wid)
    form = await parse_batch(request, settings)
    try:
        pairs = form.multi_items()
        if not pairs or any(key != "files" or not isinstance(value, UploadFile) for key, value in pairs):
            raise HTTPException(422, "Provide one or more file parts named files")
        return await run_in_threadpool(store_batch, credentials, wid, [v for _, v in pairs], settings)
    finally:
        await form.close()


@router.get("/workspaces/{wid}/documents")
def list_documents(wid: str, user: Actor, db: DB, limit: int = Query(50, ge=1, le=100),
                   offset: int = Query(0, ge=0)):
    space = workspace(db, user["id"], wid)
    if space["role"] == "client":
        raise HTTPException(403, "Document review requires an accountant role")
    rows = db.all(f"SELECT {','.join('d.'+c for c in SUMMARY)},j.stage AS job_stage,j.attempts AS job_attempts,"
                  "j.error_code AS job_error_code,j.error_message AS job_error_message FROM documents d "
                  "LEFT JOIN processing_jobs j ON j.document_id=d.id AND j.generation=(SELECT MAX(generation) "
                  "FROM processing_jobs WHERE document_id=d.id) WHERE d.firm_id=? AND d.workspace_id=? "
                  "ORDER BY d.created_at DESC,d.id LIMIT ? OFFSET ?", (space["firm_id"], wid, limit, offset))
    return rows


@router.get("/documents/{did}")
def metadata(did: str, user: Actor, db: DB):
    doc = document(db, user["id"], did, "metadata")
    return {k: doc[k] for k in SUMMARY}


@router.get("/documents/{did}/status")
def status(did: str, user: Actor, db: DB):
    doc = document(db, user["id"], did, "status")
    return {"document_id": did, "status": doc["status"], "job": latest_job(db, did)}


@router.get("/documents/{did}/original")
def original(did: str, user: Actor, db: DB):
    doc = document(db, user["id"], did, "original")
    headers = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
               "Content-Security-Policy": "sandbox; default-src 'none'",
               "Content-Disposition": "inline; filename*=UTF-8''" + quote(doc["filename"], safe="")}
    return Response(originals.get(db, did), media_type=doc["mime_type"], headers=headers)


@router.post("/documents/{did}/retry", status_code=202)
def retry(did: str, user: Actor, db: DB):
    doc = document(db, user["id"], did, "retry")
    if not db.sqlite:
        db.run("SELECT id FROM firms WHERE id=? FOR SHARE", (doc["firm_id"],))
        db.run("SELECT id FROM documents WHERE id=? FOR UPDATE", (did,))
        doc = document(db, user["id"], did, "retry")
    previous = latest_job(db, did)
    if not previous or doc["status"] != "failed" or previous["status"] != "failed":
        raise HTTPException(409, "Only failed processing jobs can be retried")
    if previous["generation"] > get_settings().max_manual_retries:
        raise HTTPException(409, "Retry limit reached")
    jid = enqueue(db, doc, previous["generation"] + 1)
    db.run("UPDATE documents SET status='queued' WHERE id=?", (did,))
    audit(db, user["id"], doc["firm_id"], "document.retried", did, doc["workspace_id"])
    return {"document_id": did, "job_id": jid, "status": "queued"}


def extraction_result(db, user, did, action):
    doc = document(db, user["id"], did, action)
    if doc["status"] != "ready":
        raise HTTPException(409, f"Extraction unavailable while document is {doc['status']}")
    row = db.one("SELECT payload FROM extraction_snapshots WHERE document_id=? AND generation=?",
                 (did, doc["published_generation"]))
    if row is None:
        raise HTTPException(503, "Published extraction unavailable")
    headers = {"Cache-Control": "private, no-store"}
    if action == "export":
        headers["Content-Disposition"] = f'attachment; filename="{did}.json"'
    return JSONResponse(json.loads(row["payload"]), headers=headers)


@router.get("/documents/{did}/extraction")
def extraction(did: str, user: Actor, db: DB):
    return extraction_result(db, user, did, "extraction")


@router.get("/documents/{did}/export")
def export(did: str, user: Actor, db: DB):
    return extraction_result(db, user, did, "export")


@router.get("/documents/{did}/pages/{page}/image")
def page_image(did: str, page: int, user: Actor, db: DB):
    """Render one page of the original as PNG for the inspector and citation previews."""
    doc = document(db, user["id"], did, "citation")
    if page < 1 or (doc["page_count"] and page > doc["page_count"]):
        raise HTTPException(404, "Page unavailable")
    data = originals.get(db, did)
    from app.rendering import render_page
    try:
        png = render_page(data, doc["mime_type"], page)
    except (ValueError, RuntimeError):
        raise HTTPException(404, "Page unavailable")
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=300"})
