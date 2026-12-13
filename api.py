import asyncio
import io
import json
import os
import secrets
import sqlite3
import textwrap
import time
import uuid
from contextlib import closing
from pathlib import Path
from typing import Literal

import jwt
from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.security import HTTPBearer
from pydantic import BaseModel
from reportlab.pdfgen.canvas import Canvas

from workflow import flow

app = FastAPI(title="AI-Powered Cybersecurity Platform")
samples = json.loads(Path("samples.json").read_text())
secret = os.environ["JWT_SECRET"]
if len(secret) < 32:
    raise RuntimeError("Use at least 32 characters")
url = os.getenv("DATABASE_URL")


def sql(statement, *args):
    if url:
        import psycopg

        conn = psycopg.connect(url)
        statement = statement.replace("?", "%s")
    else:
        conn = sqlite3.connect(os.getenv("LOCAL_DB", "demo.db"))
    with closing(conn):
        cur = conn.execute(statement, args)
        rows = cur.fetchall() if cur.description else []
        conn.commit()
        return rows


sql(
    "CREATE TABLE IF NOT EXISTS cases(id text primary key,tenant text,status text,body text,created double precision)"
)


class Login(BaseModel):
    tenant: Literal["amber", "blue"]
    role: Literal["analyst", "reviewer"]
    password: str


@app.post("/login")
def login(data: Login):
    expected = os.environ[f"{data.tenant}_{data.role}".upper()]
    if not expected or not secrets.compare_digest(
        data.password.encode(), expected.encode()
    ):
        raise HTTPException(401)
    return {
        "token": jwt.encode(
            dict(tenant=data.tenant, role=data.role, exp=int(time.time()) + 3600),
            secret,
            algorithm="HS256",
        )
    }


def user(auth=Depends(HTTPBearer())):
    try:
        return jwt.decode(
            auth.credentials,
            secret,
            algorithms=["HS256"],
            options={"require": ["exp", "role", "tenant"]},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(401)


def event(t, i, status):
    if os.getenv("REDIS_URL"):
        from redis import Redis, RedisError

        try:
            Redis.from_url(os.environ["REDIS_URL"], socket_timeout=2).xadd(
                "reviews:" + t, {"id": i, "status": status}, maxlen=500
            )
        except RedisError:
            pass  # advisory feed, durable state lives in SQL


@app.get("/events")
def events(u=Depends(user)):
    if not os.getenv("REDIS_URL"):
        return []
    from redis import Redis

    return Redis.from_url(os.environ["REDIS_URL"], decode_responses=True).xrevrange(
        "reviews:" + u["tenant"], count=10
    )


@app.get("/cases")
def cases(u=Depends(user)):
    return [
        dict(id=i, status=status, **json.loads(body))
        for i, status, body in sql(
            "SELECT id,status,body FROM cases WHERE tenant=? ORDER BY created DESC",
            u["tenant"],
        )
    ]


@app.post("/cases/{sample}")
async def create(sample: int, u=Depends(user)):
    if u["role"] != "analyst":
        raise HTTPException(403)
    if not 0 <= sample < len(samples):
        raise HTTPException(404)
    body = await asyncio.wait_for(flow.ainvoke({"finding": samples[sample]}), 120)
    i = str(uuid.uuid4())
    await asyncio.to_thread(
        sql,
        "INSERT INTO cases VALUES(?,?,?,?,?)",
        i,
        u["tenant"],
        "pending",
        json.dumps(body),
        time.time(),
    )
    await asyncio.to_thread(event, u["tenant"], i, "pending")
    return {"id": i}


@app.post("/review/{i}/{decision}")
def review(i: str, decision: Literal["approved", "rejected"], u=Depends(user)):
    if u["role"] != "reviewer":
        raise HTTPException(403)
    if not sql(
        "UPDATE cases SET status=? WHERE tenant=? AND id=? AND status='pending' RETURNING id",
        decision,
        u["tenant"],
        i,
    ):
        raise HTTPException(409)
    event(u["tenant"], i, decision)
    return {"status": decision}


def render(data, fmt):
    if fmt == "json":
        return json.dumps(data, indent=2).encode()
    lines = [
        "# Security review",
        "Synthetic finding",
        *[f"## {k.title()}\n{v}" for k, v in data.items()],
    ]
    content = "\n\n".join(lines)
    if fmt == "md":
        return content.encode()
    buf = io.BytesIO()
    pdf = Canvas(buf)
    y = 790
    for line in content.splitlines():
        for chunk in textwrap.wrap(line, 74) or [""]:
            if y < 50:
                pdf.showPage()
                y = 790
            pdf.setFont("Helvetica-Bold" if chunk.startswith("#") else "Helvetica", 11)
            pdf.drawString(45, y, chunk.lstrip("# "))
            y -= 16
    pdf.save()
    return buf.getvalue()


@app.get("/report/{i}/{fmt}")
def report(i: str, fmt: Literal["json", "pdf", "md"], u=Depends(user)):
    t = u["tenant"]
    rows = sql(
        "SELECT body FROM cases WHERE tenant=? AND id=? AND status='approved'", t, i
    )
    if not rows:
        raise HTTPException(404)
    d = json.loads(rows[0][0])
    payload = render({"case": i, "status": "approved", **d.pop("finding"), **d}, fmt)
    mime = {
        "json": "application/json",
        "md": "text/markdown",
        "pdf": "application/pdf",
    }[fmt]
    if os.getenv("MINIO_ENDPOINT"):
        from minio import Minio

        store = Minio(
            os.environ["MINIO_ENDPOINT"],
            "localadmin",
            os.environ["STORE_PASSWORD"],
            secure=False,
        )
        if not store.bucket_exists("reports"):
            store.make_bucket("reports")
        store.put_object(
            "reports",
            f"{t}/{i}.{fmt}",
            io.BytesIO(payload),
            len(payload),
            content_type=mime,
        )
    return Response(
        payload,
        media_type=mime,
        headers={"Content-Disposition": f"attachment; filename={i}.{fmt}"},
    )
