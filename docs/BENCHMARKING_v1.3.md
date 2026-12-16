# MandateMesh v1.3 — Local benchmark instructions

The included benchmark measures the latency of an allowed synthetic `invoice.read` authorization request through the local FastAPI application and SQLite database. It uses an isolated temporary SQLite database and does not modify the normal `backend/mandatemesh.db`.

## Run on the development laptop

Open PowerShell and run:

```powershell
cd "A:\hackathon projects\acttrident\MandateMesh\backend"
.\.venv\Scripts\Activate.ps1
python benchmark.py --iterations 200 --warmup 25 --output ..\docs\benchmark-results-v1.3.json
```

The script reports:

- CPU model/name and logical processor count (as reported by Windows/Python)
- Windows version/platform and machine architecture
- Python version and implementation
- Warm-up and measured iteration counts
- Mean, median, p95, minimum, maximum and standard-deviation latency
- Authorization decision counts

Use the output from the project laptop as the benchmark evidence. Do not substitute measurements from another computer or from the Render hosted service.

## How to describe the result

This is a **local micro-benchmark**, not a production throughput or hosted-latency benchmark. It uses FastAPI `TestClient` in-process with SQLite and measures one allowed synthetic invoice-read authorization path. It includes local application/test-client/database overhead, but excludes internet latency, Render hosting, external tool execution, LLM inference, concurrent load, and production infrastructure effects. State the test machine and exact iteration count alongside any reported number.

Keep the generated JSON file with the submission evidence. Do not claim that this benchmark is a penetration test, full-system stress test, or proof of production scalability.
