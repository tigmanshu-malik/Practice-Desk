import os
import secrets
import tempfile
import unittest

from fastapi import HTTPException
from fastapi.testclient import TestClient
from app.core.config import get_settings


class IntegrationCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        url = os.getenv("PRACTICE_TEST_DATABASE_URL", "sqlite:///" + cls.tmp.name + "/test.db")
        if not url.startswith("sqlite:///") and not url.endswith("/practice_desk_test"):
            raise RuntimeError("Use a dedicated practice_desk_test database")
        from unittest.mock import patch
        cls.env = patch.dict(os.environ, APP_ENV="test", DATABASE_URL=url, SECRET_KEY=secrets.token_hex(32),
                             REDIS_URL="redis://localhost:6379/15")
        cls.env.start()
        cls.addClassCleanup(cls.env.stop)
        get_settings.cache_clear()
        cls.addClassCleanup(get_settings.cache_clear)
        from app.db import migrate
        from app.main import app
        cls.app = app
        migrate()
        migrate()

    def setUp(self):
        self.tag = secrets.token_hex(5)

    def signup(self, name):
        client = TestClient(self.app, client=(self.tag, 1234)) if self.custom_client_supported() else TestClient(self.app)
        body = {"email": name + self.tag + "@example.test", "password": "unit-tests-only-" + self.tag}
        result = client.post("/api/v1/auth/register", json=body)
        self.assertEqual(result.status_code, 201, result.text)
        uid = result.json()["id"]
        login = client.post("/api/v1/auth/login", json=body)
        self.assertEqual(login.status_code, 200, login.text)
        client.headers["Authorization"] = "Bearer " + login.json()["access_token"]
        return client, uid

    @staticmethod
    def custom_client_supported():
        import inspect
        return "client" in inspect.signature(TestClient).parameters

    def firm(self, c):
        res = c.post("/api/v1/firms", json={"name": "Test practice"})
        self.assertEqual(res.status_code, 201, res.text)
        return "/api/v1/firms/" + res.json()["id"]

    def ws(self, c, firm):
        res = c.post(firm + "/workspaces", json={"name": "Client"})
        self.assertEqual(res.status_code, 201, res.text)
        return res.json()["id"]


class PhaseTwo(IntegrationCase):
    def test_liveness_and_required_auth(self):
        c = TestClient(self.app)
        self.assertEqual(c.get("/health").json()["status"], "ok")
        self.assertEqual(c.get("/api/v1/firms").status_code, 401)
        self.assertEqual(c.get("/api/v1/workspaces/missing").status_code, 401)

    def test_tenant_matrix_and_immediate_revocation(self):
        owner, oid = self.signup("owner")
        other, _ = self.signup("other")
        staff, uid = self.signup("staff")
        client, cid = self.signup("client")
        admin, aid = self.signup("admin")
        self.assertEqual(staff.get("/api/v1/firms").json(), [])
        f, g = self.firm(owner), self.firm(other)
        w, v, external = self.ws(owner, f), self.ws(owner, f), self.ws(other, g)
        for user, role in [(uid, "accountant"), (cid, "client"), (aid, "admin")]:
            self.assertEqual(owner.put(f+"/members/"+user, json={"role": role}).status_code, 200)
        def read(c, target):
            return c.get("/api/v1/workspaces/"+target).status_code
        for account, member in [(staff, uid), (client, cid)]:
            self.assertEqual(read(account, w), 404)
            assignment = f+"/workspaces/"+w+"/members/"+member
            self.assertEqual(admin.put(assignment).status_code, 200)
            self.assertEqual(read(account, w), 200)
            self.assertEqual(read(account, v), 404)
            self.assertEqual(read(account, external), 404)
            self.assertEqual([row["id"] for row in account.get(f+"/workspaces").json()], [w])
            self.assertEqual(account.post(f+"/workspaces", json={"name": "Denied"}).status_code, 403)
            self.assertEqual(admin.delete(assignment).status_code, 204)
            self.assertEqual(read(account, w), 404)
        self.assertEqual(read(other, w), 404)
        self.assertEqual(owner.put(f+"/workspaces/"+external+"/members/"+uid).status_code, 404)
        self.assertEqual(admin.put(f+"/members/"+uid,json={"role":"admin"}).status_code, 403)
        self.assertEqual(admin.delete(f+"/members/"+oid).status_code, 403)
        self.assertEqual(read(admin, v), 200)
        self.assertEqual(owner.delete(f+"/members/"+aid).status_code, 204)
        self.assertEqual(read(admin, v), 404)
        self.assertEqual(admin.get(f+"/members").status_code, 404)

    def test_document_policy_and_composite_foreign_key(self):
        from app.db import transaction
        from app.policies import document
        owner, oid = self.signup("firm")
        guest, gid = self.signup("guest")
        outsider, xid = self.signup("outsider")
        firm = self.firm(owner)
        foreign = self.firm(outsider)
        w, wrong = self.ws(owner, firm), self.ws(outsider, foreign)
        fid = firm.split("/")[-1]
        owner.put(firm+"/members/"+gid,json={"role":"client"})
        owner.put(firm+"/workspaces/"+w+"/members/"+gid)
        def insert(db, doc, wid):
            db.run("""INSERT INTO documents(id,firm_id,workspace_id,filename,mime_type,sha256,storage_key,
                      size_bytes,created_by,created_at,status) VALUES (?,?,?,'a.pdf','application/pdf',?,?,1,?,1,'queued')""",
                   (doc, fid, wid, doc, doc, oid))
        with transaction() as db:
            insert(db, self.tag, w)
            for action in ("original", "status", "export", "citation"):
                self.assertEqual(document(db, oid, self.tag, action)["id"], self.tag)
                with self.assertRaises(HTTPException) as denied:
                    document(db, xid, self.tag, action)
                self.assertEqual(denied.exception.status_code, 404)
            self.assertEqual(document(db, gid, self.tag, "citation")["id"], self.tag)
            with self.assertRaises(HTTPException) as denied:
                document(db, gid, self.tag, "export")
            self.assertEqual(denied.exception.status_code, 403)
        with self.assertRaises(Exception) as invalid:
            with transaction() as db:
                insert(db, self.tag+"bad", wrong)
        self.assertIn("foreign key", str(invalid.exception).lower())

    def test_cookie_rotation_logout_and_expiry(self):
        import jwt
        c, uid = self.signup("session")
        path = "/api/v1/auth/"
        hdr = {"X-Practice-Session": "1"}
        old_cookie = c.cookies["pd_refresh"]
        self.assertEqual(c.post(path+"refresh").status_code, 403)
        renewed = c.post(path+"refresh", headers=hdr)
        self.assertEqual(renewed.status_code, 200, renewed.text)
        self.assertNotEqual(old_cookie, c.cookies["pd_refresh"])
        replay = TestClient(self.app)
        replay.cookies.set("pd_refresh", old_cookie)
        self.assertEqual(replay.post(path+"refresh",headers=hdr).status_code, 401)
        token = renewed.json()["access_token"]
        claims = jwt.decode(token, options={"verify_signature":False})
        claims["exp"] = 1
        expired = jwt.encode(claims, get_settings().secret_key, algorithm="HS256")
        self.assertEqual(c.get(path+"me", headers={"Authorization":"Bearer "+expired}).status_code, 401)
        self.assertEqual(c.post(path+"logout", headers=hdr).status_code, 204)
        self.assertEqual(c.get(path+"me").status_code, 401)
        self.assertEqual(c.get(path+"me", headers={"Authorization":"Bearer "+token}).status_code, 401)

    def test_rate_limit_and_registration(self):
        c, uid = self.signup("login")
        payload = {"email": "LOGIN"+self.tag+"@example.test", "password":"incorrect-password"}
        self.assertEqual(c.post("/api/v1/auth/register",json=payload).status_code, 409)
        for _ in range(9):
            self.assertEqual(c.post("/api/v1/auth/login",json=payload).status_code, 401)
        self.assertEqual(c.post("/api/v1/auth/login",json=payload).status_code, 429)
        from app.db import transaction
        with transaction() as db:
            self.assertTrue(db.one("SELECT password_hash FROM users WHERE id=?", (uid,))["password_hash"].startswith("$argon2id$"))

    def test_role_changes_are_scoped_to_one_firm(self):
        actor, uid = self.signup("two-firms")
        boss, _ = self.signup("boss")
        first = self.firm(actor)
        second = self.firm(boss)
        mine, theirs = self.ws(actor, first), self.ws(boss, second)
        member = second + "/members/" + uid
        boss.put(member, json={"role":"accountant"})
        boss.put(second + "/workspaces/" + theirs + "/members/" + uid)
        self.assertEqual(actor.get("/api/v1/workspaces/" + theirs).status_code, 200)
        boss.put(member, json={"role":"client"})
        self.assertEqual(actor.get("/api/v1/workspaces/" + theirs).status_code, 404)
        self.assertEqual(actor.get("/api/v1/workspaces/" + mine).json()["role"], "owner")

    def test_concurrent_refresh_has_one_winner(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        logged_in, _ = self.signup("rotation")
        cookie = logged_in.cookies["pd_refresh"]
        barrier = Barrier(2)

        def refresh_once():
            with TestClient(self.app) as client:
                client.cookies.set("pd_refresh", cookie)
                barrier.wait(timeout=5)
                return client.post("/api/v1/auth/refresh", headers={"X-Practice-Session":"1"}).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            attempts = [pool.submit(refresh_once) for _ in range(2)]
            self.assertEqual(sorted(request.result() for request in attempts), [200, 401])


if __name__ == "__main__":
    unittest.main()
