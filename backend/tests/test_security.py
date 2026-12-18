"""Phase 10: object-level authorization on new endpoints, stale memberships, injection and headers."""
from pathlib import Path

from app import cache, search
from app.ai import OfflineProvider
from app.db import transaction
from app.worker import run_once
from test_phase3 import PhaseThree

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"


class Security(PhaseThree):
    def setUp(self):
        super().setUp()
        cache.clear()
        search._recent.clear()
        with transaction() as db:
            db.run("UPDATE processing_jobs SET status='parked' WHERE status IN ('queued','processing')")
        p = next(FIXTURES.rglob("01_text_invoice.pdf"))
        self.did = self.send((p.name, p.read_bytes())).json()["items"][0]["document_id"]
        while run_once(OfflineProvider()):
            pass
        self.fid = self.f.rsplit("/", 1)[1]

    def member(self, name, role, assign=True):
        client, uid = self.signup(name)
        email = name + self.tag + "@example.test"
        res = self.owner.post(self.f + "/members", json={"email": email, "role": role})
        self.assertEqual(res.status_code, 201, res.text)
        if assign:
            self.assertEqual(self.owner.put(f"{self.f}/workspaces/{self.w}/members/{uid}").status_code, 200)
        return client, uid

    def test_add_member_by_email_requires_admin_and_hides_unknown_accounts(self):
        staff, _ = self.member("staff", "accountant")
        self.assertEqual(staff.post(self.f + "/members", json={"email": "x@example.test", "role": "client"}).status_code, 403)
        self.assertEqual(self.owner.post(self.f + "/members", json={"email": "nobody@example.test", "role": "client"}).status_code, 404)
        outsider, _ = self.signup("outsider")
        self.assertEqual(outsider.post(self.f + "/members", json={"email": "nobody@example.test", "role": "client"}).status_code, 404)
        listed = self.owner.get(f"{self.f}/workspaces/{self.w}/members").json()
        self.assertEqual([m["role"] for m in listed], ["accountant"])
        self.assertEqual(staff.get(f"{self.f}/workspaces/{self.w}/members").status_code, 403)

    def test_client_user_limits_and_page_images(self):
        client, _ = self.member("client", "client")
        doc = "/api/v1/documents/" + self.did
        self.assertEqual(client.get(doc + "/pages/1/image").status_code, 200)
        self.assertEqual(client.get(doc + "/pages/1/image").headers["content-type"], "image/png")
        for path in ("/original", "/export", "/extraction"):
            self.assertEqual(client.get(doc + path).status_code, 403, path)
        self.assertEqual(client.post(doc + "/retry").status_code, 403)
        self.assertEqual(client.get(f"/api/v1/workspaces/{self.w}/documents").status_code, 403)
        self.assertEqual(client.post(f"/api/v1/workspaces/{self.w}/chat", json={"question": "Northbay"}).status_code, 200)
        outsider, _ = self.signup("outsider")
        self.assertEqual(outsider.get(doc + "/pages/1/image").status_code, 404)
        self.assertEqual(self.owner.get(doc + "/pages/99/image").status_code, 404)

    def test_stale_membership_loses_access_immediately(self):
        staff, uid = self.member("staff", "accountant")
        chat = f"/api/v1/workspaces/{self.w}/chat"
        self.assertEqual(staff.post(chat, json={"question": "Northbay"}).status_code, 200)
        self.assertEqual(self.owner.delete(f"{self.f}/workspaces/{self.w}/members/{uid}").status_code, 204)
        self.assertEqual(staff.post(chat, json={"question": "Northbay"}).status_code, 404)
        self.owner.put(f"{self.f}/workspaces/{self.w}/members/{uid}")
        self.assertEqual(self.owner.delete(f"{self.f}/members/{uid}").status_code, 204)
        self.assertEqual(staff.post(chat, json={"question": "Northbay"}).status_code, 404)
        self.assertEqual(staff.get("/api/v1/documents/" + self.did + "/pages/1/image").status_code, 404)

    def test_injection_strings_are_inert(self):
        chat = f"/api/v1/workspaces/{self.w}/chat"
        for q in ("' OR 1=1 --", "<script>alert(1)</script>", "Northbay'); DROP TABLE documents; --"):
            res = self.owner.post(chat, json={"question": q})
            self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(self.owner.get(f"/api/v1/documents/{self.did}/status").json()["status"], "ready")
        history = self.owner.get(f"/api/v1/workspaces/{self.w}/history")
        self.assertEqual(history.headers["content-type"], "application/json")

    def test_security_headers_and_rate_limit(self):
        res = self.owner.get("/health")
        self.assertIn("frame-ancestors 'none'", res.headers["content-security-policy"])
        self.assertEqual(res.headers["x-content-type-options"], "nosniff")
        chat = f"/api/v1/workspaces/{self.w}/chat"
        codes = [self.owner.post(chat, json={"question": f"q{i}"}).status_code for i in range(search.RATE_LIMIT + 1)]
        self.assertEqual(codes[-1], 429)
        self.assertNotIn(429, codes[:-1])


for _name in [n for n in dir(PhaseThree) if n.startswith("test")]:
    setattr(Security, _name, None)
