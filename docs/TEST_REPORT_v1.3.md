# MandateMesh v1.3 — Judge Demo Mode Test Report

## Backend regression suite

- Environment: project development laptop, Windows PowerShell, Python virtual environment.
- Command: `python -m pytest -q`
- Result: **30 passed, 1 warning** (9.11 seconds).
- Warning: Starlette's installed TestClient dependency emits an AnyIO `BlockingPortal` deprecation warning. It did not fail any test.
- Scope: existing authorization, Tool DNA, evidence-chain and deployment-guard tests, plus v1.3 demo-session tests.

## Frontend production build and dependency audit

- Environment: project development laptop, Windows PowerShell.
- `npm ci`: completed; 67 packages audited.
- `npm audit`: **0 vulnerabilities**.
- Build command: `npm run build`.
- Build result: **passed** with Vite 6.4.6; 1,571 modules transformed; completed in 3.30 seconds.
- Output: `dist/index.html`, CSS bundle and JavaScript bundle generated successfully.

## New v1.3 test coverage

1. Public session issuance returns a short-lived judge-demo token, not the master API token.
2. Demo tokens can access the intended read-only and synthetic workflow endpoints.
3. Demo tokens cannot register tools or approve Tool DNA fingerprints.
4. Demo mandates are scoped to the `invoice-agent` and `supplier:ACME-001` synthetic resource.
5. Demo sessions cannot access another session's mandates.
6. Runtime requests are restricted to predefined synthetic actions/resources.
7. Expired and revoked demo sessions are rejected.
8. Session issuance is rate-limited.
9. Demo-owned events are tagged and remain verifiable in the evidence chain.
10. Tool DNA schema drift is simulated as a per-session overlay; it quarantines runtime use only for that judge session.
11. A separate judge session and the shared approved tool registry remain unchanged during another session's drift simulation.
12. The judge can restore the original trusted baseline without re-approving or modifying the shared registry.

## Manual deployment verification

The project author reports that the deployed public judge demo is working. For repeatable review, verify the public console in a private/incognito browser, create a new judge session, and exercise mandate approval, a permitted and denied action, session-local Tool DNA drift/restore, and evidence-chain verification.

## Benchmark status

The laptop-specific v1.3 benchmark has **not yet been recorded in this report**. Run the instructions in [BENCHMARKING_v1.3.md](BENCHMARKING_v1.3.md) and commit the generated `benchmark-results-v1.3.json`. Report the machine details and measured iteration count with the latency values; do not use authoring-environment or hosted-service numbers as laptop measurements.

## Demonstration video status

The recording is a submission deliverable and must be created by the project team. Use the five-minute walkthrough in [DEMO_SCRIPT.md](DEMO_SCRIPT.md), upload the final video to a judge-accessible location, and add the URL to the README or submission notes.

## Limitations

- The demo uses synthetic invoice data and predefined actions/resources; no real payment or external financial system is connected.
- Render Free uses ephemeral SQLite storage. Session and evidence records can be lost after service restart/redeploy or spin-down.
- This is a controlled hackathon demonstration, not production authentication or a production financial integration.
- The test suite and local micro-benchmark do not constitute an independent penetration test, full load test, or proof of production scalability.
