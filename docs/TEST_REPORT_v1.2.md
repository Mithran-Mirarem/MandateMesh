# MandateMesh v1.2 deployment patch — validation report

## Automated backend tests

Result in the patch-authoring environment: **20 passed**.

The test suite includes the existing authorization, tool-integrity, evidence-chain, and preflight tests, plus deployment-gate checks for:

- Public health endpoint remains reachable.
- API read and mutation endpoints reject missing or incorrect bearer tokens when token protection is enabled.
- Correct bearer token permits an API request.
- Authentication failures include CORS headers for an allowlisted local origin so the browser can display the access-token gate.
- Production configuration rejects the default local signing secret or missing API token.
- Production configuration requires an explicit HTTPS CORS allowlist.
- CORS preflight permits `Authorization` and `Content-Type` for the allowed local development origin.

Authoring environment: Python 3.13.5, FastAPI 0.128.2, Starlette 0.50.0, Pydantic 2.13.5, pytest 9.0.2. This is not the same dependency environment as the team's pinned Python 3.12 installation; rerun `python -m pytest -q` on the team's laptop after applying the patch.

## Frontend source validation

- JSX syntax transpilation check: passed.
- A full Vite production build was **not** run in this authoring environment after adding the access-token screen. Run `npm run build` in the team's frontend environment.

## Render Blueprint validation

- `render.yaml` parsed as YAML.
- Blueprint contains one Python API service and one Vite static site.
- The Blueprint generates server-side signing and API access secrets; no secret values are committed.

## Important limitations

- This is a shared-token demo access gate, not per-user authentication, reviewer identity, or RBAC.
- Render Free filesystem is ephemeral. SQLite records can be lost on restart, redeploy, or spin-down.
- The frontend uses the same API token for users who have been given demo access. Share it with judges only through the event's private access channel.
- The API still uses a local SQLite database and deterministic synthetic adapters; no real business system is integrated.
