# AI-Powered Cybersecurity Platform

![Python](https://img.shields.io/badge/Python-3.12-245485) ![FastAPI](https://img.shields.io/badge/API-FastAPI-00796B) ![LangGraph](https://img.shields.io/badge/workflow-LangGraph-583698)

A local review desk for synthetic security findings. An analyst selects a finding, checks the suggested corrective action against a short policy guide, and hands the draft to a reviewer. Only approved cases can be exported.

**Try it** with the billing portal sample. The sample describes missing MFA on a privileged account. The workflow retrieves the enrollment guide and looks up the team's fictional review deadline. Compare the action with the guide before approving the report.

## Start with Docker Compose

Use Python 3.12 and Docker Compose v2. Run from the project directory.

```bash
python3 setup_demo.py
docker compose up --build
```

1. Open [Streamlit](http://localhost:8501). The setup script generates a private local .env file once. Use the value of AMBER_ANALYST for the amber analyst account.
2. Select a sample and click **Draft review**. Inspect the guide, deadline and action.
3. Sign out and sign in as the amber reviewer using AMBER_REVIEWER. Approve or reject the draft. Decisions are final for that case.
4. For an approved case, select PDF, Markdown or JSON, then **Prepare report** and **Download**. Compose also archives each prepared file in MinIO.
5. Switch to blue with the matching BLUE_ANALYST or BLUE_REVIEWER password to see a separate queue.

Stop with `docker compose down`. Database and artifact volumes persist. Keep .env private and retain it for subsequent starts.

## Architecture

```mermaid
flowchart TD
  UI[Streamlit] --> API[FastAPI and JWT]
  API --> W[LangGraph]
  W --> R[pgvector guide lookup]
  W --> M[MCP review policy]
  R --> D[Draft action]
  M --> D
  D --> J[Optional model evaluation]
  J --> P[Pending review in PostgreSQL]
  API --> P
  API --> E[Redis Streams]
  P --> H{Reviewer decision}
  H -->|Approve| F[Report export and MinIO]
  H -->|Reject| X[Closed]
```

AsyncIO runs guide retrieval alongside a local MCP stdio request. The three guides use binary word features and cosine distance in pgvector. This small vocabulary is designed for the included samples. The local SQLite fallback uses term overlap. No external targets or arbitrary uploads are accepted.

## Optional AI and tracing

Offline mode copies the guide into the draft and explicitly skips evaluation. To enable two paid model calls per case, set ENABLE_AI=1 in .env and configure one matching provider.

| MODEL | Environment variable |
| --- | --- |
| openai:gpt-4.1-mini (default) | OPENAI_API_KEY |
| anthropic:YOUR_MODEL_ID | ANTHROPIC_API_KEY |
| google_genai:YOUR_MODEL_ID | GOOGLE_API_KEY |

Replace placeholders with model IDs available to your account. Restart with `docker compose up -d --force-recreate api`. LangChain sends synthetic context to the selected provider. The same model separately judges relevance and unsupported claims. Its recommendation is advisory. To send traces including prompts and responses to Langfuse, set LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY and LANGFUSE_BASE_URL. Token and cost reporting depends on provider metadata and configured model pricing.

## API and tests

Explore [OpenAPI](http://localhost:8000/docs). POST /login accepts tenant, role and password. Pass the returned token as a Bearer token for one hour. POST /cases/{sample} accepts indices 0 through 2. GET /cases lists tenant cases. POST /review/{id}/{decision} accepts approved or rejected. GET /report/{id}/{fmt} exports an approved case. GET /events reads recent tenant stream entries on refresh.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m unittest
# With the local API running in offline mode, add three test cases
python smoke.py
```

For a lightweight launch without Docker, generate .env once as above, then run the following in the activated virtual environment. Start Streamlit separately with `python -m streamlit run dashboard.py` in another activated terminal.

```bash
set -a
source .env
set +a
python -m uvicorn api:app
```

Lightweight mode uses demo.db and direct downloads. Redis and MinIO are disabled. CI includes Compose startup and a stream check.

## Limits

Local demonstration only. Each tenant uses shared role passwords and application-level tenant filters. The local stack uses privileged database and storage accounts. Redis events are best effort. Do not expose these services publicly or enter real incident data. No accuracy, latency or throughput benchmarks have been established.
