# MandateMesh v1.3 — Judge Demo Mode Test Report

## Backend regression suite

- Environment: Python test runner in the authoring workspace
- Result: **30 passed**
- Scope: existing v1.2 authorization, Tool DNA, evidence-chain and deployment guard tests, plus v1.3 demo-session tests.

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

## Existing security coverage retained

The previous suite continues to cover mandate approval, explicit denial, wrong-agent access, resource boundaries, Tool DNA quarantine, exact-baseline recovery, invalid signature handling, evidence tampering detection, API master-token protection, and production configuration validation.

## Limitations

- JSX syntax was parsed successfully. The frontend production build was not re-run in this authoring environment: the uploaded archive contained Windows-specific native `node_modules`, and a fresh package install timed out here. Run `npm ci`, `npm audit`, and `npm run build` on the Windows development laptop before pushing.
- The demo uses a shared synthetic dataset model with per-session ownership for mandates, events and executions.
- Render Free uses ephemeral SQLite storage. Session and evidence records can be lost after service restart/redeploy or spin-down.
- This is a controlled hackathon demonstration, not production authentication or a production financial integration.
