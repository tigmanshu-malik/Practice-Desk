import json
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Barrier
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfWriter

from app.core.config import get_settings
from app.db import transaction
from test_phase2 import IntegrationCase


def pdf(pages=1, width=72):
    buf = BytesIO()
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width, 72)
    writer.write(buf)
    return buf.getvalue()


def picture(fmt, size=(9, 7)):
    buf = BytesIO()
    Image.new("RGB", size, "navy").save(buf, fmt)
    return buf.getvalue()


class PhaseThree(IntegrationCase):
    def setUp(self):
        super().setUp()
        self.owner, self.uid = self.signup("uploader")
        self.f = self.firm(self.owner)
        self.w = self.ws(self.owner, self.f)
        self.path = "/api/v1/workspaces/" + self.w + "/documents"

    def send(self, *items, client=None, path=None):
        return (client or self.owner).post(path or self.path, files=[
            ("files", (name, data, "application/octet-stream")) for name, data in items])

    def one(self):
        response = self.send(("invoice.pdf", pdf()))
        self.assertEqual(response.status_code, 202, response.text)
        return response.json()["items"][0]

    def test_formats_content_identity_and_download(self):
        agreement = pdf(pages=24)
        image = picture("PNG")
        items = [("agreement.pdf", agreement), ("same.pdf", image), ("same.pdf", picture("JPEG")),
                 ("renamed.pdf", agreement)]
        result = self.send(*items)
        self.assertEqual(result.status_code, 202, result.text)
        rows = result.json()["items"]
        self.assertEqual(rows[0]["document_id"], rows[-1]["document_id"])
        self.assertEqual(rows[0]["job_id"], rows[-1]["job_id"])
        self.assertTrue(rows[-1]["duplicate"])
        self.assertNotEqual(rows[1]["document_id"], rows[2]["document_id"])
        self.assertEqual(len(self.owner.get(self.path).json()), 3)
        for row, (_, data), mime, pages in zip(rows, items, ["application/pdf","image/png","image/jpeg"], [24,1,1]):
            base = "/api/v1/documents/" + row["document_id"]
            self.assertEqual(self.owner.get(base).json()["page_count"], pages)
            original = self.owner.get(base+"/original")
            self.assertEqual(original.content, data)
            self.assertEqual(original.headers["content-type"], mime)
            self.assertIn("no-store", original.headers["cache-control"])
            self.assertEqual(self.owner.get(base+"/status").json()["job"]["id"], row["job_id"])
            self.assertEqual(self.owner.get(base+"/export").status_code, 409)
        other_ws = self.ws(self.owner, self.f)
        other = self.send(("a.pdf", agreement), path="/api/v1/workspaces/"+other_ws+"/documents").json()["items"][0]
        self.assertNotEqual(other["document_id"], rows[0]["document_id"])
        self.assertFalse(other["duplicate"])

    def test_private_routes_and_revocation(self):
        row = self.one()
        base = "/api/v1/documents/" + row["document_id"]
        outsider, _ = self.signup("other")
        self.firm(outsider)
        guest, gid = self.signup("client")
        staff, sid = self.signup("staff")
        for account, uid, role in [(guest, gid, "client"), (staff, sid, "accountant")]:
            self.owner.put(self.f+"/members/"+uid, json={"role":role})
            self.assertEqual(self.send(("i.pdf", pdf()), client=account).status_code, 404)
            self.owner.put(self.f+"/workspaces/"+self.w+"/members/"+uid)
            self.assertEqual(self.send(("i.pdf", pdf()), client=account).status_code, 202)
        for suffix in ("", "/status", "/original", "/extraction", "/export", "/retry"):
            method = "post" if suffix == "/retry" else "get"
            self.assertEqual(getattr(outsider,method)(base+suffix).status_code, 404)
            self.assertEqual(getattr(guest,method)(base+suffix).status_code, 403)
            self.assertEqual(getattr(TestClient(self.app),method)(base+suffix).status_code, 401)
        self.assertEqual(guest.get(self.path).status_code, 403)
        self.assertEqual(staff.get(base+"/original").status_code, 200)
        self.owner.delete(self.f+"/workspaces/"+self.w+"/members/"+sid)
        self.assertEqual(staff.get(base+"/original").status_code, 404)
        self.assertEqual(outsider.post(self.path, content=b"invalid multipart").status_code, 404)

    def test_limits_reject_whole_batch(self):
        settings = get_settings()
        cases = [
            ("max_upload_bytes", 8, [("small.png", picture("PNG"))], 413),
            ("max_request_bytes", 64, [("one.pdf", pdf())], 413),
            ("max_batch_files", 1, [("one.pdf", pdf()), ("two.pdf", pdf())], 422),
            ("max_document_pages", 1, [("one.pdf", pdf()), ("two.pdf", pdf(2))], 422),
            ("max_image_side", 8, [("one.pdf", pdf()), ("two.jpg", picture("JPEG"))], 413),
            ("max_image_pixels", 15, [("image.png", picture("PNG"))], 413),
            ("max_workspace_documents", 1, [("one.pdf", pdf()), ("two.pdf", pdf(2))], 409),
        ]
        for key, limit, files, code in cases:
            with self.subTest(key=key), patch.object(settings, key, limit):
                result = self.send(*files)
                self.assertEqual(result.status_code, code, result.text)
                self.assertEqual(self.owner.get(self.path).json(), [])
        for name, data, code in [("bill.pdf",b"plain text",415), ("bad.jpg",b"\xff\xd8\xffxx",422),
                                 ("bad.pdf",b"%PDF-1.7 broken",422)]:
            res = self.send((name,data))
            self.assertEqual(res.status_code, code, res.text)
        self.assertEqual(self.owner.get(self.path).json(), [])

    def test_concurrent_duplicate_and_quota(self):
        def race(files):
            gate = Barrier(2)
            def send_new(data):
                with TestClient(self.app) as c:
                    c.headers.update({"Authorization": self.owner.headers["Authorization"]})
                    gate.wait(5)
                    return self.send(("invoice.pdf",data), client=c)
            with ThreadPoolExecutor(max_workers=2) as pool:
                return list(pool.map(send_new, files))
        with patch.object(get_settings(), "max_workspace_documents", 1):
            same = race([pdf(), pdf()])
            self.assertEqual([r.status_code for r in same], [202,202])
            a,b = [r.json()["items"][0] for r in same]
            self.assertEqual(a["job_id"], b["job_id"])
            self.assertEqual({a["duplicate"],b["duplicate"]}, {True,False})
            self.w = self.ws(self.owner, self.f)
            self.path = "/api/v1/workspaces/"+self.w+"/documents"
            distinct = race([pdf(1), pdf(2)])
            self.assertEqual(sorted(r.status_code for r in distinct), [202,409])

    def test_storage_and_job_failure_rollback(self):
        from app import documents, originals
        for module, name in [(originals,"put"), (documents,"enqueue")]:
            real = getattr(module,name)
            count = 0
            def fail_second(*args):
                nonlocal count
                count += 1
                if count == 2:
                    raise OSError("temporary failure")
                return real(*args)
            with self.subTest(name=name), patch.object(module,name,side_effect=fail_second):
                res = self.send(("a.pdf",pdf()), ("b.pdf",pdf(2)))
                self.assertEqual(res.status_code,503,res.text)
                self.assertEqual(self.owner.get(self.path).json(), [])
                with transaction() as db:
                    self.assertEqual(db.one("SELECT COUNT(*) AS n FROM processing_jobs WHERE workspace_id=?",
                                            (self.w,))["n"], 0)
                    self.assertEqual(db.one("SELECT COUNT(*) AS n FROM document_originals o LEFT JOIN documents d "
                                            "ON d.id=o.document_id WHERE d.id IS NULL")["n"], 0)
        self.one()

    def test_retry_generation_and_export_publication(self):
        row = self.one()
        did = row["document_id"]
        base = "/api/v1/documents/"+did
        with patch.object(get_settings(), "max_manual_retries", 1):
            self.assertEqual(self.owner.post(base+"/retry").status_code,409)
            with transaction() as db:
                db.run("UPDATE documents SET status='failed' WHERE id=?",(did,))
                db.run("UPDATE processing_jobs SET status='failed' WHERE document_id=?",(did,))
            res = self.owner.post(base+"/retry")
            self.assertEqual(res.status_code,202,res.text)
            self.assertNotEqual(res.json()["job_id"],row["job_id"])
            payload = {"document_id":did,"pages":[],"warnings":[]}
            with transaction() as db:
                db.run("INSERT INTO extraction_snapshots VALUES (?,?,?)",(did,2,json.dumps(payload)))
                db.run("UPDATE documents SET status='failed' WHERE id=?",(did,))
                db.run("UPDATE processing_jobs SET status='failed' WHERE document_id=? AND generation=2",(did,))
            self.assertEqual(self.owner.post(base+"/retry").status_code,409)
            self.assertEqual(self.owner.get(base+"/extraction").status_code,409)
            with transaction() as db:
                db.run("UPDATE documents SET status='ready',published_generation=2 WHERE id=?",(did,))
                db.run("UPDATE processing_jobs SET status='ready' WHERE document_id=? AND generation=2",(did,))
            export = self.owner.get(base+"/export")
            self.assertEqual(export.json(),payload)
            self.assertIn("attachment",export.headers["content-disposition"])
            self.assertEqual(self.owner.get(base+"/extraction").json(), payload)

    def test_fifty_distinct_pdfs_and_pagination(self):
        for first in range(0,50,10):
            res = self.send(*[(f"invoice-{i}.pdf", pdf(width=72+i)) for i in range(first,first+10)])
            self.assertEqual(res.status_code,202,res.text)
        one = self.owner.get(self.path,params={"limit":25}).json()
        two = self.owner.get(self.path,params={"limit":25,"offset":25}).json()
        self.assertEqual(len({row["id"] for row in one+two}), 50)
