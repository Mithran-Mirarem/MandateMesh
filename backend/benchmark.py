"""Local MandateMesh v1.3 authorization micro-benchmark.

Run from this directory with:
    python benchmark.py --iterations 200 --warmup 25 \
        --output ../docs/benchmark-results-v1.3.json

The script creates a temporary isolated SQLite database and forces local
  development auth. It does not use or modify the normal project database.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import platform
import statistics
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Benchmark local MandateMesh v1.3 policy decisions.")
    parser.add_argument("--iterations", type=int, default=200, help="Measured requests (default: 200).")
    parser.add_argument("--warmup", type=int, default=25, help="Unmeasured warm-up requests (default: 25).")
    parser.add_argument("--output", type=Path, help="Optional path to save the JSON results.")
    args = parser.parse_args()
    if args.iterations < 20:
        parser.error("--iterations must be at least 20 for a useful p95 estimate.")
    if args.warmup < 0:
        parser.error("--warmup cannot be negative.")
    return args


def require_success(response: Any, step: str) -> dict[str, Any]:
    if response.status_code < 200 or response.status_code >= 300:
        raise RuntimeError(f"{step} failed: HTTP {response.status_code}: {response.text[:500]}")
    try:
        return response.json()
    except ValueError as exc:
        raise RuntimeError(f"{step} returned non-JSON content") from exc


def get_cpu_name() -> str:
    """Return a readable CPU model where the operating system exposes one."""
    if sys.platform == "win32":
        try:
            import winreg  # type: ignore[import-not-found]

            key_path = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
                value, _ = winreg.QueryValueEx(key, "ProcessorNameString")
                if value:
                    return str(value).strip()
        except (ImportError, OSError):
            pass
    return (
        platform.processor()
        or os.environ.get("PROCESSOR_IDENTIFIER")
        or platform.machine()
        or "Not reported by operating system"
    )


def main() -> int:
    args = parse_args()

    # Use an isolated temporary DB so benchmarking never writes to the user's
    # normal mandatemesh.db. This benchmark measures local policy/API overhead.
    with tempfile.TemporaryDirectory(prefix="mandatemesh-v1.3-benchmark-") as temp_dir:
        os.environ["MANDATEMESH_DB"] = str(Path(temp_dir) / "benchmark.db")
        os.environ["MANDATEMESH_ENV"] = "development"
        os.environ["MANDATEMESH_API_TOKEN"] = ""
        os.environ.setdefault("MANDATEMESH_SECRET", "local-benchmark-only-secret-change-me")

        # Import after environment setup because app.main reads configuration
        # at import time.
        from fastapi.testclient import TestClient
        from app.main import app

        latencies_ms: list[float] = []
        decisions: dict[str, int] = {}
        with TestClient(app) as client:
            compile_response = client.post(
                "/api/mandates/compile",
                json={
                    "task": "Read supplier invoices and prepare a report. Do not make payments.",
                    "agent_id": "benchmark-agent",
                    "resource_scope": ["supplier:ACME-001"],
                    "ttl_hours": 8,
                },
            )
            mandate = require_success(compile_response, "Mandate compilation")
            mandate_id = mandate.get("id")
            if not mandate_id:
                raise RuntimeError("Mandate compilation response did not contain an id.")

            approve_response = client.post(
                f"/api/mandates/{mandate_id}/approve",
                json={"approved": True},
            )
            require_success(approve_response, "Mandate approval")

            request_body = {
                "mandate_id": mandate_id,
                "agent_id": "benchmark-agent",
                "action": "invoice.read",
                "resource": "supplier:ACME-001",
                "parameters": {"invoice_id": "INV-1042"},
            }

            for _ in range(args.warmup):
                response = client.post("/api/actions/evaluate", json=request_body)
                result = require_success(response, "Warm-up authorization")
                if result.get("decision") != "ALLOW":
                    raise RuntimeError(f"Warm-up authorization was not ALLOW: {result.get('decision')}")

            for _ in range(args.iterations):
                started = time.perf_counter()
                response = client.post("/api/actions/evaluate", json=request_body)
                elapsed_ms = (time.perf_counter() - started) * 1000
                result = require_success(response, "Measured authorization")
                decision = str(result.get("decision", "UNKNOWN"))
                decisions[decision] = decisions.get(decision, 0) + 1
                if decision != "ALLOW":
                    raise RuntimeError(f"Measured authorization was not ALLOW: {decision}")
                latencies_ms.append(elapsed_ms)

        ordered = sorted(latencies_ms)
        p95_index = max(0, math.ceil(0.95 * len(ordered)) - 1)
        cpu_name = get_cpu_name()
        report: dict[str, Any] = {
            "benchmark": "MandateMesh v1.3 local policy authorization",
            "measured_at_utc": datetime.now(timezone.utc).isoformat(),
            "backend_version": "1.3.0",
            "environment": {
                "os": platform.platform(),
                "os_name": platform.system(),
                "os_release": platform.release(),
                "machine_architecture": platform.machine(),
                "cpu": cpu_name,
                "logical_cpu_count": os.cpu_count(),
                "python_version": platform.python_version(),
                "python_implementation": platform.python_implementation(),
            },
            "method": {
                "measured_iterations": args.iterations,
                "warmup_iterations": args.warmup,
                "transport": "FastAPI TestClient (in-process)",
                "storage": "SQLite (temporary isolated benchmark database)",
                "measured_operation": "POST /api/actions/evaluate for an allowed synthetic invoice.read action",
                "scope_note": "Includes local FastAPI/TestClient and SQLite overhead; excludes internet, Render hosting, external tools, LLM inference, and production network latency.",
            },
            "results_ms": {
                "mean": round(statistics.mean(ordered), 3),
                "median": round(statistics.median(ordered), 3),
                "p95": round(ordered[p95_index], 3),
                "min": round(ordered[0], 3),
                "max": round(ordered[-1], 3),
                "stdev": round(statistics.stdev(ordered), 3) if len(ordered) > 1 else 0.0,
            },
            "decision_counts": decisions,
        }

    rendered = json.dumps(report, indent=2)
    print(rendered)
    if args.output:
        output_path = args.output.expanduser().resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(rendered + "\n", encoding="utf-8")
        print(f"\nSaved benchmark JSON to: {output_path}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # Surface a concise, actionable failure for local runs.
        print(f"Benchmark failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
