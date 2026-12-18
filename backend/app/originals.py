"""Private, transactional original-file storage. Object handles are internal document IDs."""
from fastapi import HTTPException


def put(db, document_id, source):
    db.run("INSERT INTO document_originals(document_id,content) VALUES (?,?)",
           (document_id, source.read()))


def get(db, document_id):
    row = db.one("SELECT content FROM document_originals WHERE document_id=?", (document_id,))
    if row is None:
        raise HTTPException(503, "Original unavailable")
    return bytes(row["content"])
