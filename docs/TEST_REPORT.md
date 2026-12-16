# MandateMesh test report

## Automated backend tests

Command: `cd backend && python -m pytest -q`

Latest result after the v1.1 security patch in the authoring environment (Python 3.13.5): **16 passed**.

Covered cases:

1. Health endpoint and draft-before-approval behaviour.
2. A permitted invoice read is authorized and executes only against the local synthetic adapter.
3. Payment attempts, bank-detail changes and out-of-scope supplier reads are denied without execution.
4. Agent identity mismatch is denied.
5. Built-in tool integrity is checked even when the client omits `tool_name`.
6. Repeated registration of a changed tool definition leaves it quarantined; it cannot silently replace the approved baseline.
7. Re-verification requires explicit confirmation and the exact current candidate fingerprint.
8. The six-case preflight suite matches its expected decisions.
9. Hash-linked evidence verifies after decisions and mock executions.
10. Modifying an existing event is detected by the verifier.
11. A legacy database migration compares built-in tools against known-good definitions and quarantines drift.
12. A mismatched action-to-tool name is denied.
13. A modified mandate fails HMAC signature verification.

The 16 tests use isolated temporary SQLite databases. They are backend regression tests, not a production penetration test.

## Local micro-benchmark

Run: `cd backend && python benchmark.py`

A fresh sample run of v1.1 in the authoring environment (Python 3.13.5) produced 200 policy-evaluation requests with mean 10.033 ms, median 9.325 ms, p95 14.261 ms and max 28.021 ms. This includes local TestClient and SQLite overhead, excludes LLM inference and external tool execution, and is **not** a benchmark of the team's laptop or a production deployment. Re-run on the target machine and report its CPU, OS, Python version, iteration count and measurement method.

## Frontend verification status

The React/Vite source is updated to keep the selected mandate stable across refreshes, display approved versus observed tool fingerprints, disable repeated drift simulation while a tool is quarantined, and submit an explicit reviewer confirmation when re-verifying. A production frontend build was not run in the authoring environment because the package install timed out while accessing the registry. The team has already installed frontend dependencies locally; run `npm run build` on the laptop to verify the updated source before submission.
