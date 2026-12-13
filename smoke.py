"""Run against a running local instance using its generated demo passwords."""

import os
from pathlib import Path

import requests

base = os.getenv("API", "http://localhost:8000")
env = dict(
    line.split("=", 1) for line in Path(".env").read_text().splitlines() if "=" in line
)


def session(role):
    client = requests.Session()
    r = client.post(
        base + "/login",
        json=dict(tenant="amber", role=role, password=env["AMBER_" + role.upper()]),
        timeout=15,
    )
    r.raise_for_status()
    client.headers.update(Authorization="Bearer " + r.json()["token"])
    return client


a, b = session("analyst"), session("reviewer")
for n in range(3):
    r = a.post(f"{base}/cases/{n}", timeout=135)
    r.raise_for_status()
    i = r.json()["id"]
    d = "rejected" if n == 1 else "approved"
    b.post(f"{base}/review/{i}/{d}", timeout=10).raise_for_status()
    r = a.get(f"{base}/report/{i}/pdf", timeout=15)
    if n == 1:
        assert r.status_code == 404
    else:
        assert r.content.startswith(b"%PDF")
    if os.getenv("CHECK_STREAM"):
        assert any(e["id"] == i for _, e in a.get(base + "/events", timeout=5).json())
print("All three samples passed")
