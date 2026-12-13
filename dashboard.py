import json
import os
from pathlib import Path

import requests
import streamlit as st

st.set_page_config(page_title="Security reviews", layout="wide")
st.caption("SECURITY OPERATIONS   /   SYNTHETIC DATA")
st.title("AI-Powered Cybersecurity Platform")
s = st.session_state


def call(path, method="GET", **kwargs):
    try:
        r = requests.request(
            method,
            os.getenv("API", "http://127.0.0.1:8000") + path,
            headers={"Authorization": "Bearer " + s.get("token", "")},
            timeout=135,
            **kwargs,
        )
        if r.status_code == 401 and "token" in s:
            s.clear()
            st.rerun()
        r.raise_for_status()
        return r
    except requests.RequestException as e:
        st.error(f"Request failed. Check the API, credentials and case status. {e}")
        st.stop()


if "token" not in s:
    st.write(
        "Sign in as an analyst to draft a review or as a reviewer to decide on a report."
    )
    with st.form("login", clear_on_submit=True):
        t = st.selectbox("Workspace", ["amber", "blue"])
        role = st.radio("Role", ["analyst", "reviewer"], horizontal=True)
        password = st.text_input("Workspace role password", type="password")
        if st.form_submit_button("Sign in", type="primary"):
            token = call(
                "/login", "POST", json=dict(tenant=t, role=role, password=password)
            ).json()["token"]
            s.update(token=token, tenant=t, role=role)
            st.rerun()
    st.stop()
st.sidebar.header(s.tenant.title() + " / " + s.role)
if st.sidebar.button("Sign out"):
    s.clear()
    st.rerun()
st.sidebar.button("Refresh queue")
if s.role == "analyst":
    samples = json.loads(Path("samples.json").read_text())
    n = st.selectbox(
        "Select a finding",
        range(len(samples)),
        format_func=lambda i: samples[i]["issue"],
    )
    if st.button("Draft review", type="primary"):
        with st.spinner("Retrieving guidance and drafting a review"):
            call(f"/cases/{n}", "POST")
        st.rerun()
rows = call("/cases").json()
for col, state in zip(st.columns(3), ["pending", "approved", "rejected"]):
    col.metric(state.title(), sum(r["status"] == state for r in rows))
st.subheader("Review queue")
if not rows:
    st.info("No reviews yet. An analyst can start with a sample finding.")
for r in rows:
    f, i = r["finding"], r["id"]
    with st.expander(
        f"{f['severity']} • {f['asset']} • {r['status']} • {i[:8]}",
        expanded=r == rows[0],
    ):
        st.write(f["issue"])
        st.caption(r["target"] + " / " + r["model"])
        for label, k in [
            ("Guide", "guide"),
            ("Action", "draft"),
            ("Evaluation", "judgement"),
        ]:
            st.text(label + "  —  " + r[k])
        if s.role == "reviewer" and r["status"] == "pending":
            for col, d in zip(st.columns(2), ["approved", "rejected"]):
                if col.button(
                    d[:-1].capitalize() if d == "approved" else "Reject", key=i + d
                ):
                    call(f"/review/{i}/{d}", "POST")
                    st.rerun()
        if r["status"] == "approved":
            fmt = st.selectbox("Report format", ["pdf", "md", "json"], key=i)
            if st.button("Prepare report", key="prepare" + i):
                st.download_button(
                    "Download",
                    call(f"/report/{i}/{fmt}").content,
                    i + "." + fmt,
                    key="download" + i,
                )
with st.sidebar.expander("Recent events"):
    for _, e in call("/events").json():
        st.text(e["id"][:8] + " • " + e["status"])
