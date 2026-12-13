import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

tmp = tempfile.TemporaryDirectory()
with patch.dict(
    os.environ,
    dict(
        LOCAL_DB=tmp.name + "/test.db",
        JWT_SECRET="x" * 40,
        AMBER_ANALYST="a",
        AMBER_REVIEWER="b",
        BLUE_REVIEWER="c",
    ),
    clear=True,
):
    import api
client = TestClient(api.app)


def login(role, password, tenant="amber"):
    r = client.post("/login", json=dict(role=role, password=password, tenant=tenant))
    return {"Authorization": "Bearer " + r.json()["token"]}


class Demo(unittest.TestCase):
    def setUp(self):
        p = patch.dict(
            os.environ,
            dict(
                PATH=os.environ["PATH"],
                HOME=os.environ.get("HOME", "/tmp"),
                LOCAL_DB=tmp.name + "/test.db",
                AMBER_ANALYST="a",
                AMBER_REVIEWER="b",
                BLUE_REVIEWER="c",
            ),
            clear=True,
        )
        p.start()
        self.addCleanup(p.stop)

    def test_auth(self):
        self.assertIn(client.get("/cases").status_code, [401, 403])
        self.assertEqual(
            client.post(
                "/login", json=dict(tenant="amber", role="analyst", password="bad")
            ).status_code,
            401,
        )

    def test_workflow(self):
        a, b, c = (
            login("analyst", "a"),
            login("reviewer", "b"),
            login("reviewer", "c", "blue"),
        )
        i = client.post("/cases/0", headers=a).json()["id"]
        path = f"/review/{i}/approved"
        report = f"/report/{i}/"
        self.assertEqual(client.get("/cases", headers=c).json(), [])
        self.assertEqual(client.post(path, headers=c).status_code, 409)
        self.assertEqual(client.post(path, headers=a).status_code, 403)
        self.assertEqual(client.get(report + "pdf", headers=a).status_code, 404)
        self.assertEqual(client.post(path, headers=b).status_code, 200)
        self.assertEqual(client.post(path, headers=b).status_code, 409)
        self.assertEqual(client.get(report + "json", headers=c).status_code, 404)
        for fmt, signature in [("pdf", b"%PDF"), ("md", b"# Security"), ("json", b"{")]:
            self.assertTrue(
                client.get(report + fmt, headers=a).content.startswith(signature)
            )
