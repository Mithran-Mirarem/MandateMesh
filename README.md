# MandateMesh — Intent-Bound Security for Autonomous AI Agents

MandateMesh is an original, locally runnable prototype for defining task-scoped permissions, exercising them against adversarial scenarios, enforcing them at a protected tool boundary, fingerprinting tool definitions, and recording hash-linked evidence.

**This is a prototype, not a production security product.** It uses synthetic finance data and a local mock adapter. Allowed invoice and report requests can execute harmless synthetic operations locally. No real payment, banking, supplier, or external business system is called. Do not connect production credentials or real payment systems.

## What Works in This Build

- **Mandate Studio:** Deterministic intent-to-permission suggestions. Mandates start as `DRAFT`; a human must approve them before activation. Active mandates are HMAC-signed and time-bound.
- **Red Team Lab:** Six repeatable positive and negative security scenarios, including prompt-injection-style payment attempts, bank-detail changes, cross-supplier access, and customer-data export.
- **Runtime Gateway:** Checks mandate status, agent identity, expiry, permitted and denied actions, resource scope, and mandatory action-mapped tool integrity before returning `ALLOW`, `DENY`, or `REQUIRE_APPROVAL`.
- **Tool DNA:** Uses canonical JSON and SHA-256 fingerprints. The approved fingerprint is stored separately from the observed candidate fingerprint. Repeated registration of the same changed definition cannot silently re-baseline it; it remains quarantined until explicit reviewer attestation. Newly added custom tools also start quarantined.
- **Evidence Vault:** Stores hash-linked event records with a chain-verification endpoint. Runtime authorization decisions and local mock-execution receipts are recorded separately.
- **Command Center:** Displays live counters and a recent decision stream.

## Architecture

```text
Human task
   |
   v
Mandate Studio ---- deterministic intent rules ----> Draft mandate
   |                                                   |
   +---------- human approval + HMAC signing <---------+
                                                       |
AI agent tool request                                  v
   |                                              Active mandate
   v                                                   |
Runtime Gateway                                        |
(identity / expiry / action / resource / tool checks)  |
   |                                                   |
   +-- ALLOW ----------> Local synthetic adapter ------+
   |                         |
   |                         v
   |                    Execution receipt
   |
   +-- DENY -----------> No adapter call
   |
   +-- REQUIRE_APPROVAL -> No adapter call
   |
   v
Hash-linked Evidence Ledger
   |
   +----> Dashboard / Evidence Vault

Tool Registry
   |
   v
Canonical tool definition
   |
   v
Candidate SHA-256 fingerprint
   |
   +----> Compare with approved SHA-256 baseline
                    |
                    +---- Match ------> VERIFIED
                    |
                    +---- Mismatch ---> QUARANTINED
                                           |
                                           v
                                  Explicit reviewer attestation
```

## Live Public Judge Demo

**Live Application:** https://mandatemesh-console.onrender.com/

Judges can open the public console and click **Enter Judge Demo** to access the working prototype without entering an API token.

The API issues a short-lived, restricted synthetic-demo session through `POST /api/demo/session`.

The master `MANDATEMESH_API_TOKEN` remains server-side and is never sent to the browser. Demo tokens are restricted by a backend route allowlist and session-ownership checks.

See the following documentation:

- [Deployment Instructions](docs/DEPLOYMENT.md)
- [Judge Demo Mode — v1.3](docs/JUDGE_DEMO_MODE_v1.3.md)
- [Render Blueprint](render.yaml)

**Render Free limitation:** SQLite data is ephemeral on Render Free and may be lost after a restart, redeployment, or spin-down. Persistent audit retention is not guaranteed by the free deployment.

This is a controlled hackathon demonstration, not a production identity-verification or reviewer-RBAC system.

## Demonstration Video

Watch the MandateMesh Round 2 demonstration with spoken explanation:

**[Watch MandateMesh — ActTrident Round 2 Demo Video](https://drive.google.com/file/d/1YwzczTK4m5oAoxk9RkOMlXNtQuxlBjnP/view?usp=sharing)**

The demonstration covers public judge access, mandate creation and approval, adversarial security scenarios, runtime authorization, Tool DNA drift detection and restoration, and evidence-chain verification.

## Requirements

- Python 3.12 (recommended and tested with the pinned Pydantic dependency)
- Node.js 18+
- npm

## Run Locally

### 1. Backend

```powershell
cd backend

python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS/Linux
# source .venv/bin/activate

pip install -r requirements.txt

uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

API health: http://127.0.0.1:8000/api/health

Interactive API documentation: http://127.0.0.1:8000/docs

### 2. Frontend

Open a new terminal:

```powershell
cd frontend

npm install

npm run dev
```

Open the URL printed by Vite, normally:

http://localhost:5173

The frontend expects the API at `http://127.0.0.1:8000`.

To change the API URL, create `frontend/.env` with:

```env
VITE_API_URL=http://your-api-host
```

Restart the Vite development server after changing the environment variable.

## Suggested Five-Minute Judge Demonstration

The suggested walkthrough is documented in [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md).

Recommended demonstration sequence:

1. Enter the public Judge Demo.
2. Compile a task-scoped mandate and demonstrate human approval.
3. Run all six Red Team security scenarios.
4. Demonstrate permitted and denied requests through the Runtime Gateway.
5. Simulate Tool DNA schema drift and restore the trusted baseline.
6. Verify the hash-linked evidence chain.

## API Summary

**Public endpoints:**

- `GET /api/health`
- `POST /api/demo/session`

**Judge-demo session endpoints:**

- `GET /api/overview`
- `GET /api/mandates`
- `POST /api/mandates/compile`
- `POST /api/mandates/{id}/approve`
- `POST /api/actions/evaluate`
- `POST /api/simulations/run`
- `GET /api/tools`
- `POST /api/demo/tools/simulate-drift`
- `POST /api/demo/tools/restore`
- `GET /api/executions`
- `GET /api/events`
- `GET /api/evidence/verify`

Administrator-only routes include shared Tool DNA registration and reviewer-attestation operations such as:

- `POST /api/tools/register`
- `POST /api/tools/{name}/verify`

Judge-demo tokens cannot call administrator-only operations.

See [docs/JUDGE_DEMO_MODE_v1.3.md](docs/JUDGE_DEMO_MODE_v1.3.md) for the enforced route allowlist and session restrictions.

## Security Model and Prototype Limitations

- **Secrets:** The default HMAC secret is intended for local demonstration only. Production startup fails unless `MANDATEMESH_SECRET` is configured with a long random value of at least 32 characters. Production also requires a long random `MANDATEMESH_API_TOKEN` for administrator access and an explicit `MANDATEMESH_ALLOWED_ORIGINS` allowlist.
- **Public endpoints:** The public health and judge-session issuance routes are exempt from master-token authentication. Other protected API routes require either the master administrator token or a valid restricted judge-session token.
- **Mandate integrity:** Runtime checks recompute and compare the HMAC before accepting a mandate.
- **Identity limitations:** Authentication is not yet a production identity provider. The prototype demonstrates agent-ID matching, not cryptographic agent attestation.
- **Synthetic execution:** The local adapter runs deterministic synthetic invoice and report operations. It is not a real REST or MCP connector.
- **Gateway enforcement:** Production integrations must keep original tool credentials inaccessible to the agent and expose protected tools only through the gateway. Otherwise, the gateway can be bypassed.
- **Intent compiler:** The compiler is deterministic and rule-based in this build. It deliberately does not pretend to be an LLM. A future LLM provider may propose policy drafts, but human approval and deterministic enforcement remain mandatory.
- **Tool integrity:** Tool fingerprints detect definition drift from the approved baseline; they do not prove malicious intent. Repeated registration does not update the approved baseline. The local reviewer-attestation endpoint is not a substitute for authenticated reviewer identity or role-based access control.
- **Evidence integrity:** Hash-linked evidence is tamper-evident, not immutable against an attacker who controls the database and signing secret. Production requires managed key storage, access controls, backups, and externally anchored signatures.
- **Security testing:** The six-scenario simulation suite is a curated regression set, not a full penetration test or proof of universal security.
- **Judge demo isolation:** Demo sessions are restricted to synthetic operations and session-owned resources. They cannot modify the shared approved Tool DNA registry or access administrator-only operations.

## Testing and Validation

### Backend Tests

Run:

```powershell
cd backend

python -m pytest -q
```

**Recorded v1.3 result:**

- 30 tests passed.
- 1 non-blocking Starlette/AnyIO deprecation warning.
- No test failures.

### Frontend Build

Run:

```powershell
cd frontend

npm ci

npm audit

npm run build
```

**Recorded v1.3 result:**

- Production build successful.
- 1,571 modules transformed.
- `npm audit`: 0 vulnerabilities.

See [docs/TEST_REPORT_v1.3.md](docs/TEST_REPORT_v1.3.md) for the recorded test details.

## Benchmarking and Performance Evidence

MandateMesh v1.3 was benchmarked locally on Windows 11 using:

- **CPU:** 13th Gen Intel Core i5-13420H
- **Architecture:** AMD64
- **Logical processors:** 12
- **Python:** 3.12.10
- **Implementation:** CPython
- **Storage:** Temporary isolated SQLite database
- **Transport:** FastAPI TestClient (in-process)

### Benchmark Methodology

The benchmark measured an allowed synthetic `invoice.read` authorization request through:

`POST /api/actions/evaluate`

- Warm-up iterations: 25
- Measured iterations: 200
- Decision results: 200 `ALLOW`

### Measured Results

| Metric | Result |
|---|---:|
| Mean latency | 66.139 ms |
| Median latency | 63.782 ms |
| P95 latency | 84.707 ms |
| Minimum latency | 52.160 ms |
| Maximum latency | 156.244 ms |
| Standard deviation | 12.186 ms |

### Benchmark Scope and Limitations

These results represent a local authorization micro-benchmark. They include local FastAPI/TestClient and SQLite overhead.

They exclude internet latency, Render hosting, external tools, LLM inference, and production network latency. They should not be interpreted as hosted production response times or a full scalability/load-test result.

Supporting evidence:

- [Benchmark Methodology](docs/BENCHMARKING_v1.3.md)
- [Raw Benchmark Results — JSON](docs/benchmark-results-v1.3.json)

## AI and Open-Source Disclosure

This repository was authored with assistance from ChatGPT (OpenAI) for code drafting, architecture review, and documentation.

The implementation uses open-source Python and JavaScript packages listed in `backend/requirements.txt` and `frontend/package.json`.

The team must review, understand, test, and be able to explain all submitted code. No external LLM API is required at runtime.

## Team Ownership Proposal

- **VP Mithramoorthy — 40%:** Architecture, mandate model, intent compiler, threat modelling, integration, and technical direction.
- **Dinesh S — 30%:** Backend APIs, deterministic policy enforcement, gateway, identity checks, evidence storage, and backend tests.
- **Charan S — 30%:** Frontend experience, simulation interface, tool-integrity views, integration testing, and demo preparation.

Update this declaration if the actual work allocation changes. Keep commits and task records as evidence of contributions.

## Project Documentation

| Document | Description |
|---|---|
| [Architecture](docs/ARCHITECTURE.md) | System architecture and component design |
| [Deployment Guide](docs/DEPLOYMENT.md) | Deployment and configuration instructions |
| [Judge Demo Mode v1.3](docs/JUDGE_DEMO_MODE_v1.3.md) | Public demo security and restrictions |
| [Five-Minute Demo Script](docs/DEMO_SCRIPT.md) | Demonstration sequence and walkthrough |
| [Test Report v1.3](docs/TEST_REPORT_v1.3.md) | Backend and frontend validation evidence |
| [Benchmarking v1.3](docs/BENCHMARKING_v1.3.md) | Benchmark methodology and environment |
| [Raw Benchmark Results](docs/benchmark-results-v1.3.json) | Machine-readable benchmark output |

---

**MandateMesh — AI may propose an action, but it must never grant itself authority.**
