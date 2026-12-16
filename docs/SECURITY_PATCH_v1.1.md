# MandateMesh v1.1 — Security patch notes

## Why this patch exists

Review of the v1.0 source found two Tool DNA enforcement gaps:

1. The tool table stored only one fingerprint. Registering a changed definition replaced that value; a second identical registration then compared equal to the now-replaced value and could mark the changed definition VERIFIED.
2. Runtime tool-integrity checks ran only when a caller supplied `tool_name`. The UI did not supply it, so the normal UI path could skip Tool DNA enforcement.

## Corrections

- Store `approved_fingerprint` / `approved_definition` separately from the currently observed `fingerprint` / `definition`. New custom tools start quarantined without an approved baseline.
- Compare every registration against the approved baseline. A changed candidate remains QUARANTINED, including on repeated registration.
- Newly registered custom tools begin in quarantine with no approved baseline. Re-verification requires `expected_fingerprint`, `reviewer`, and `confirm=true`. The server checks that the candidate has not changed since it was inspected. The reviewer label is only a local prototype attestation and must be replaced by authenticated identity and role authorization for production.
- Derive required tool identity from the requested action on the backend, even when the frontend omits `tool_name`. Reject mismatched supplied tool names.
- Migrate existing v1.0 SQLite databases. For built-in tools, compare current definitions against this release's known-good defaults; quarantine any mismatch during migration.
- Add a local synthetic adapter for authorized invoice read/extract/report operations. `executed=true` now means that synthetic adapter produced a local result; it never represents a real payment or external business action.
- Stabilize selected mandate state across periodic frontend refreshes.

## Verification

Backend regression suite: `16 passed` in the authoring environment. Frontend build must be run on the team's machine after replacing the updated frontend source.
