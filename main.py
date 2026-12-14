import os
import socket
import platform
import time
from collections import deque
from datetime import datetime, timezone
import psutil
import httpx
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse

app = FastAPI()
START_TIME = time.time()
ACTIVITY_LOG = deque(maxlen=30)
BUILD_NUMBER = os.getenv("BUILD_NUMBER", "local-dev")
DEPLOY_ENV = os.getenv("DEPLOY_ENV", "Public Cloud (AWS EC2 + k3s)")
LAMBDA_URL = os.getenv("LAMBDA_URL", "")


def log_event(event_type: str, detail: str):
    ACTIVITY_LOG.appendleft({
        "time": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "type": event_type,
        "detail": detail,
    })


log_event("BOOT", f"Pod {socket.gethostname()} started | Jenkins Build #{BUILD_NUMBER}")


@app.get("/api/telemetry")
async def get_telemetry(request: Request):
    uptime_sec = int(time.time() - START_TIME)
    mem = psutil.virtual_memory()
    lambda_status = {"status": "Not Linked", "latency_ms": None, "payload": None}

    if LAMBDA_URL:
        t0 = time.time()
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.get(LAMBDA_URL)
                lambda_status["status"] = f"HTTP {resp.status_code}"
                lambda_status["latency_ms"] = round((time.time() - t0) * 1000, 1)
                lambda_status["payload"] = resp.text[:160]
        except Exception as exc:
            lambda_status["status"] = f"Error: {type(exc).__name__}"

    client_ip = request.client.host if request.client else "unknown"
    log_event("TELEMETRY_POLL", f"Live metrics fetched by {client_ip}")

    return {
        "environment": DEPLOY_ENV,
        "jenkins_build": f"#{BUILD_NUMBER}",
        "pod_hostname": socket.gethostname(),
        "os_platform": f"{platform.system()} {platform.release()}",
        "server_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "uptime_seconds": uptime_sec,
        "cpu_percent": psutil.cpu_percent(interval=0.1),
        "ram_percent": mem.percent,
        "lambda": lambda_status,
        "logs": list(ACTIVITY_LOG),
    }


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    client_ip = request.client.host if request.client else "unknown"
    log_event("PAGE_VIEW", f"Dashboard opened from {client_ip}")
    return """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Hybrid Cloud Live Monitor</title>
  <style>
    body { font-family: system-ui, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 16px; }
    .container { max-width: 680px; margin: auto; }
    h1 { font-size: 1.3rem; color: #38bdf8; margin-bottom: 4px; }
    .sub { font-size: 0.85rem; color: #94a3b8; margin-bottom: 16px; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; margin-bottom: 16px; }
    .card { background: #1e293b; border: 1px solid #334155; border-radius: 10px; padding: 12px; }
    .label { font-size: 0.72rem; text-transform: uppercase; color: #94a3b8; }
    .val { font-size: 1.02rem; font-weight: 600; margin-top: 4px; word-break: break-all; }
    .ok { color: #4ade80; }
    .log-box { background: #020617; border: 1px solid #334155; border-radius: 10px; padding: 12px; max-height: 260px; overflow-y: auto; font-family: monospace; font-size: 0.8rem; }
    .log-row { border-bottom: 1px solid #1e293b; padding: 6px 0; }
    .tag { background: #0369a1; color: #fff; padding: 2px 6px; border-radius: 4px; font-size: 0.7rem; margin-right: 6px; }
  </style>
</head>
<body>
  <div class="container">
    <h1>Hybrid Cloud Live Telemetry</h1>
    <div class="sub" id="env">Loading environment...</div>
    <div class="grid">
      <div class="card"><div class="label">Jenkins Build</div><div class="val ok" id="bld">Loading...</div></div>
      <div class="card"><div class="label">Pod / Container ID</div><div class="val" id="pod">Loading...</div></div>
      <div class="card"><div class="label">CPU / RAM Usage</div><div class="val" id="res">Loading...</div></div>
      <div class="card"><div class="label">Server Uptime</div><div class="val" id="up">Loading...</div></div>
      <div class="card"><div class="label">AWS Lambda Ping</div><div class="val" id="lam">Loading...</div></div>
      <div class="card"><div class="label">Live Server Clock</div><div class="val" id="clk">Loading...</div></div>
    </div>
    <div class="card" style="margin-bottom:16px;">
      <div class="label">Live AWS Lambda Response</div>
      <div class="val" style="font-size:0.82rem; font-family:monospace;" id="lam_body">Waiting...</div>
    </div>
    <div class="label" style="margin-bottom:6px;">Live Backend Activity Log (Newest First)</div>
    <div class="log-box" id="logs"></div>
  </div>
  <script>
    async function refreshMetrics() {
      const res = await fetch('/api/telemetry');
      const d = await res.json();
      document.getElementById('env').textContent = d.environment + ' • Auto-refreshing every 5s';
      document.getElementById('bld').textContent = d.jenkins_build;
      document.getElementById('pod').textContent = d.pod_hostname;
      document.getElementById('res').textContent = d.cpu_percent + '% CPU | ' + d.ram_percent + '% RAM';
      document.getElementById('up').textContent = d.uptime_seconds + 's (' + d.os_platform + ')';
      document.getElementById('clk').textContent = d.server_utc;
      document.getElementById('lam').textContent = d.lambda.status + (d.lambda.latency_ms ? ' (' + d.lambda.latency_ms + 'ms)' : '');
      document.getElementById('lam_body').textContent = d.lambda.payload || 'Not configured';
      document.getElementById('logs').innerHTML = d.logs.map(l =>
        `<div class="log-row"><span class="tag">${l.type}</span><strong>${l.time}</strong> — ${l.detail}</div>`
      ).join('');
    }
    refreshMetrics();
    setInterval(refreshMetrics, 5000);
  </script>
</body>
</html>"""