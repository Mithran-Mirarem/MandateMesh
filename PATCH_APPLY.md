# Apply MandateMesh v1.1 Security Patch

## Before you start

1. Stop the backend with `Ctrl+C` in the Uvicorn terminal.
2. Stop Vite with `Ctrl+C` in the frontend terminal.
3. Back up the local database file if it exists:

   `backend\mandatemesh.db`

   Example PowerShell command from the MandateMesh project root:

   ```powershell
   Copy-Item .\backend\mandatemesh.db .\backend\mandatemesh.before-v1.1.db
   ```

4. Extract this ZIP into the parent folder of your existing `MandateMesh` directory and allow source files to be overwritten. The ZIP contains source and documentation, not your `.venv`, `node_modules`, or local SQLite database.

## Start again

### Backend terminal

```powershell
cd "A:\hackathon projects\acttrident\MandateMesh\backend"
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -q
python -m uvicorn app.main:app --reload --port 8000
```

The existing v1.0 SQLite database is migrated automatically. The migration compares built-in tool definitions with this release's known-good defaults. If a built-in tool's current definition differs, it is quarantined. Existing mandate and evidence rows are not deleted.

### Frontend terminal

```powershell
cd "A:\hackathon projects\acttrident\MandateMesh\frontend"
npm run dev
```

The already-installed `node_modules` can be reused. Then run a production build check:

```powershell
npm run build
```

## Required v1.1 regression test sequence

1. Open Tool DNA and note the `APPROVED` and `OBSERVED` fingerprints.
2. Click **Simulate schema drift once**.
3. Confirm the modified tool becomes `QUARANTINED` and the approved fingerprint remains unchanged.
4. Confirm the drift button is disabled while a tool is quarantined.
5. Open Runtime Gateway and evaluate `invoice.read` for `supplier:ACME-001`. It must return `DENY` while the mapped `invoice.read` tool is quarantined.
6. Return to Tool DNA. Review the exact observed fingerprint and use **Review & approve** only after inspection. This local prototype uses a reviewer attestation field; it is not production authentication.
7. Confirm the tool returns to `VERIFIED` and the approved fingerprint now equals the reviewed candidate.
8. Re-test invoice read (expected `ALLOW`) and payment/bank/cross-supplier requests (expected `DENY`).
9. Verify the evidence chain.

## Important

This remains a local prototype using synthetic data. The reviewer label is not authenticated identity; production needs login, authorization roles, protected signing keys, tenant isolation, rate limits and real isolated adapters. Never connect production bank credentials or real payment systems to this prototype.
