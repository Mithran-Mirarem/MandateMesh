# MandateMesh — Intent-bound security for autonomous AI agents

MandateMesh is an original, locally runnable prototype for defining task-scoped permissions, exercising them against adversarial scenarios, enforcing them at a protected tool boundary, fingerprinting tool definitions, and recording hash-linked evidence.

**This is a prototype, not a production security product.** It uses synthetic finance data and a local mock adapter. Allowed invoice/report requests can execute harmless synthetic operations locally; no real payment, banking, supplier or external business system is called. Do not connect production credentials or real payment systems.

## What works in this build

- **Mandate Studio:** deterministic intent-to-permission suggestions; mandates start as `DRAFT`; a human must approve before activation; active mandates are HMAC-signed and time-bound.
- **Red Team Lab:** six repeatable positive and negative scenarios, including prompt-injection-style payment attempts, bank-detail changes, cross-supplier access, and customer export.
- **Runtime Gateway:** checks mandate status, agent identity, expiry, allowed/denied actions, resource scope, and mandatory action-mapped tool integrity before returning `ALLOW`, `DENY`, or `REQUIRE_APPROVAL`.
- **Tool DNA:** canonical JSON + SHA-256 fingerprints. The approved fingerprint is stored separately from the observed candidate fingerprint. Repeated registration of the same changed definition cannot silently re-baseline it; it remains quarantined until explicit reviewer attestation. Newly added custom tools also start quarantined.
- **Evidence Vault:** hash-linked event records with a chain verification endpoint. Runtime authorization decisions and local mock-execution receipts are separately recorded.
- **Command Center:** live counters and recent decision stream.

## Architecture

```text
Human task
   │
   ▼
Mandate Studio ── deterministic intent rules ──► Draft mandate
   │                                                │
   └──────────────── human approval + HMAC signing ◄┘
                                                    │
AI agent tool request                               ▼
   │                                          Active mandate
   ▼                                                │
Runtime Gateway ── identity / expiry / action / resource / mapped-tool checks
   │
   ├── ALLOW ──► local synthetic adapter ──► execution receipt
   ├── DENY ──► no adapter call
   └── REQUIRE_APPROVAL ──► no adapter call
   │
   ▼
Hash-linked Evidence Ledger ──► Dashboard / Evidence Vault

Tool Registry ── canonical definition ──► candidate SHA-256
       │                                  approved SHA-256 baseline
       └── mismatch ──► quarantine ──► explicit reviewer attestation
```

## Requirements

- Python 3.12 (recommended and tested for the pinned Pydantic dependency)
- Node.js 18+
- npm

## Public judge demo deployment (v1.3)

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md), [docs/JUDGE_DEMO_MODE_v1.3.md](docs/JUDGE_DEMO_MODE_v1.3.md), and the root `render.yaml` Blueprint. Judges open the public console and click **Enter Judge Demo**. The API issues a 30-minute restricted synthetic-demo session through `POST /api/demo/session`; the master `MANDATEMESH_API_TOKEN` remains server-side and is never sent to the browser. Demo tokens are limited by a backend route allowlist and session ownership checks. This is a controlled hackathon demo, not per-user identity verification or production reviewer RBAC.

**Free Render limitation:** SQLite data is ephemeral on Render Free and can be lost on restart, redeploy, or spin-down. Do not claim persistent audit retention for the Free deployment.

## Run locally

### 1. Backend

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

API health: http://127.0.0.1:8000/api/health  
Interactive API docs: http://127.0.0.1:8000/docs

### 2. Frontend (new terminal)

```bash
cd frontend
npm install
npm run dev
```

Open the URL printed by Vite (normally http://localhost:5173).

The frontend expects the API at `http://127.0.0.1:8000`. To change it, create `frontend/.env` with `VITE_API_URL=http://your-api-host` and restart Vite.

## Suggested judge demo (5 minutes)

Use the current v1.3 public Judge Demo flow and the timed walkthrough in [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md). It covers one-click session entry, mandate compilation and approval, Red Team scenarios, runtime allow/deny decisions, session-local Tool DNA drift and restore, and evidence-chain verification.

## Demonstration video

Watch the MandateMesh Round 2 demonstration with spoken explanation: [MandateMesh — Round 2 Demo Video](https://drive.google.com/file/d/1YwzczTK4m5oAoxk9RkOMlXNtQuxlBjnP/view?usp=sharing).

## API summary

- Public: `GET /api/health`, `POST /api/demo/session`.
- Judge-demo session routes: `GET /api/overview`, `GET /api/mandates`, `POST /api/mandates/compile`, `POST /api/mandates/{id}/approve`, `POST /api/actions/evaluate`, `POST /api/simulations/run`, `GET /api/tools`, `POST /api/demo/tools/simulate-drift`, `POST /api/demo/tools/restore`, `GET /api/executions`, `GET /api/events`, `GET /api/evidence/verify`.
- Administrator-only routes include shared Tool DNA registration and reviewer-attestation operations such as `POST /api/tools/register` and `POST /api/tools/{name}/verify`; judge-demo tokens cannot call them. See [docs/JUDGE_DEMO_MODE_v1.3.md](docs/JUDGE_DEMO_MODE_v1.3.md) for the enforced allowlist.

## Security model and prototype limitations

- The default HMAC secret is for local demonstration only. Production startup fails unless `MANDATEMESH_SECRET` is set to a long random value (at least 32 characters). Production also requires a long random `MANDATEMESH_API_TOKEN` for administrator access and an explicit `MANDATEMESH_ALLOWED_ORIGINS` allowlist. The public health and judge-session issuance routes are exempt; the other API routes require either the master token or a valid restricted judge-session token. Runtime checks recompute and compare the HMAC before accepting a mandate.
- Authentication is not yet a production identity provider; the prototype demonstrates agent-ID matching, not cryptographic agent attestation.
- The local adapter runs only deterministic synthetic invoice/report operations. It is not a real REST/MCP connector. A production deployment must keep original tool credentials inaccessible to the agent and expose protected tools only through the gateway; otherwise the gateway can be bypassed.
- The intent compiler is deterministic and rule-based in this build. It is deliberately transparent and does not pretend to be an LLM. A future LLM provider can propose policy drafts, but human approval and deterministic enforcement remain mandatory.
- Tool fingerprints detect definition drift from the approved baseline; they do not prove malicious intent. Repeated registration does not update the approved baseline. The local reviewer-attestation endpoint is not a substitute for authenticated reviewer identity or role-based access control.
- Hash-linked evidence is tamper-evident, not immutable against an attacker who controls the database and signing secret. Production requires managed key storage, access controls, backups, and externally anchored signatures.
- The simulation suite is a curated regression set, not a full penetration test or proof of universal security.

## Tests

```bash
cd backend
pytest -q
```

## AI and open-source disclosure

This repository was authored with assistance from ChatGPT (OpenAI) for code drafting, architecture review, and documentation. The implementation uses open-source Python and JavaScript packages listed in `backend/requirements.txt` and `frontend/package.json`. The team must review, understand, test, and be able to explain all submitted code. No external LLM API is required at runtime.

## Team ownership proposal

- VP Mithramoorthy — 40%: architecture, mandate model, intent compiler, threat modelling, integration and technical direction.
- Dinesh S — 30%: backend APIs, deterministic policy enforcement, gateway, identity checks, evidence storage and backend tests.
- Charan S — 30%: frontend experience, simulation interface, tool integrity views, integration testing and demo preparation.

Update this declaration if actual work allocation changes; keep commits and task records as evidence of contributions.


## Public Judge Demo Mode (v1.3)

Judges can click **Enter Judge Demo** on the public console. The API issues a 30-minute, restricted synthetic-data session; the master API token is never sent to the browser. Demo sessions can create and approve only their own synthetic invoice mandates, run controlled simulations, inspect evidence, and simulate/restore a session-local Tool DNA drift overlay. They cannot modify the shared approved Tool DNA registry, use unlisted resources, or access administrator-only operations. See [docs/JUDGE_DEMO_MODE_v1.3.md](docs/JUDGE_DEMO_MODE_v1.3.md) for the enforced restrictions.

## Benchmarking and submission evidence

Run the laptop-specific local micro-benchmark using [docs/BENCHMARKING_v1.3.md](docs/BENCHMARKING_v1.3.md). The benchmark uses a temporary isolated SQLite database and reports environment details and latency statistics. It is not a hosted performance or full load test. The five-minute judge walkthrough is in [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md); add the final judge-accessible video URL here or in the submission notes after recording.

See [v1.3 Judge Demo Mode Test Report](docs/TEST_REPORT_v1.3.md) for the recorded test results and remaining evidence items.
