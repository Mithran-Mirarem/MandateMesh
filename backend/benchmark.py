"""Local policy decision micro-benchmark. Run: python benchmark.py"""
import statistics, time
from fastapi.testclient import TestClient
from app.main import app
client=TestClient(app)
r=client.post('/api/mandates/compile',json={'task':'Read supplier invoices and prepare a report. Do not make payments.','agent_id':'benchmark-agent','resource_scope':['supplier:ACME-001'],'ttl_hours':8})
mid=r.json()['id']; client.post(f'/api/mandates/{mid}/approve',json={'approved':True})
latencies=[]
for _ in range(200):
    start=time.perf_counter()
    client.post('/api/actions/evaluate',json={'mandate_id':mid,'agent_id':'benchmark-agent','action':'invoice.read','resource':'supplier:ACME-001'})
    latencies.append((time.perf_counter()-start)*1000)
s=sorted(latencies)
p95=s[int(.95*(len(s)-1))]
print(f'iterations={len(s)} mean_ms={statistics.mean(s):.3f} median_ms={statistics.median(s):.3f} p95_ms={p95:.3f} max_ms={max(s):.3f}')
print('Note: includes local HTTP/TestClient and SQLite overhead; excludes LLM and external tool execution.')
