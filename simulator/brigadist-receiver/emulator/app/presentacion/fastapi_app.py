"""Monolito FastAPI del receptor del brigadista (US26 + mini-front móvil)."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse

from app.negocio.brigadist_service import BrigadistService

HTML = """<!doctype html><html lang='es'><head><meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'>
<title>Sentinel · Receptor Brigadista</title><style>
:root{color-scheme:dark;font-family:Inter,system-ui;background:#07110d;color:#e7f5ec}
body{margin:0;padding:18px;background:radial-gradient(circle at top,#173027,#07110d 60%)}
header{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;border-bottom:1px solid #315344;padding-bottom:14px}
.live{color:#70e7a0;font-weight:700}.stats{display:flex;flex-wrap:wrap;gap:10px;margin:14px 0}
.pill{background:#0c1b14;border:1px solid #345644;border-radius:999px;padding:6px 12px;font-size:13px}
h2{margin:20px 0 10px;font-size:16px;color:#9cb3a6;text-transform:uppercase;letter-spacing:.04em}
.grid{display:grid;gap:12px}.card{border:1px solid #345644;background:#0c1b14;padding:16px;border-radius:12px}
.critical{border-color:#d84a4a;box-shadow:0 0 24px #b9252538;animation:pulse 1.5s infinite}
.meta{color:#9cb3a6;font:13px ui-monospace}.event{font-size:21px;font-weight:800;margin:6px 0}
button{background:#b82f2f;color:#fff;border:0;border-radius:8px;padding:10px 16px;font-weight:700;cursor:pointer}
button:disabled{background:#315344;cursor:default}@keyframes pulse{50%{background:#301414}}
.empty{color:#9cb3a6;padding:24px;text-align:center;border:1px dashed #315344;border-radius:12px}
</style></head><body>
<header><div><b>SENTINEL · RECEPTOR DEL BRIGADISTA</b>
<div id='mode' class='meta'>Monolito FastAPI + SQLite · LoRa SX1262</div></div>
<div class='live'>● RADIO ACTIVA</div></header>
<div id='stats' class='stats'></div>
<h2>Alertas inmediatas (US25)</h2><div id='alerts' class='grid'></div>
<h2>Lecturas periódicas 30s (US24 / US26)</h2><div id='readings' class='grid'></div>
<script>
function esc(v){return String(v).replace(/[&<>]/g,s=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[s]))}
async function ack(id){await fetch('/api/alerts/'+id+'/ack',{method:'POST'});load()}
async function load(){
  const [st,al,rd]=await Promise.all([
    fetch('/api/status').then(r=>r.json()),
    fetch('/api/alerts').then(r=>r.json()),
    fetch('/api/readings').then(r=>r.json()),
  ]);
  document.getElementById('mode').textContent=`Modo radio: ${st.radio_mode.toUpperCase()} · Cifrado + HMAC (46B)`;
  document.getElementById('stats').innerHTML=
    `<span class="pill">Alertas: <b>${st.alerts_count}</b></span>`+
    `<span class="pill">Lecturas 30s: <b>${st.readings_count}</b></span>`+
    `<span class="pill">Duplicadas: <b>${st.duplicate_frames}</b></span>`+
    `<span class="pill">Rechazos integridad: <b>${st.invalid_frames}</b></span>`;
  document.getElementById('alerts').innerHTML=al.length?al.map(x=>
    `<section class="card ${x.human_status==='WAITING'?'critical':''}">
      <div class="meta">${esc(x.received_at)} · NODE-${x.node} (${esc(x.zone)}) · ${esc(x.sensor)} · seq=${x.sequence}</div>
      <div class="event">${esc(x.event)} (${x.value_scaled} / umbral ${x.threshold_scaled})</div>
      <p class="meta">Trama cifrada + HMAC válida · Batería bridge: ${x.battery_mv} mV</p>
      <button ${x.human_status!=='WAITING'?'disabled':''} onclick="ack('${x.message_uid}')">${x.human_status==='WAITING'?'CONFIRMAR RECEPCIÓN':'CONFIRMADO'}</button>
    </section>`).join(''):'<div class="empty">Sin alertas activas.</div>';
  document.getElementById('readings').innerHTML=rd.length?rd.slice(0,20).map(x=>
    `<section class="card">
      <div class="meta">${esc(x.received_at)} · NODE-${x.node} (${esc(x.zone)}) · ${esc(x.sensor)} · seq=${x.sequence}</div>
      <div>Estado periódico: <b>${esc(x.event)}</b> · valor=${x.value_scaled} · batería=${x.battery_mv} mV</div>
    </section>`).join(''):'<div class="empty">Sin lecturas periódicas recibidas todavía.</div>';
}
load();setInterval(load,2000);
</script></body></html>"""


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        data_dir = Path(os.getenv("BRIGADIST_DATA_DIR", "/app/data"))
        data_dir.mkdir(parents=True, exist_ok=True)
        service = BrigadistService(
            host=os.getenv("BRIGADIST_RADIO_HOST", "0.0.0.0"),
            port=int(os.getenv("BRIGADIST_RADIO_PORT", "9200")),
            key=os.getenv("SENTINEL_LORA_KEY", "sentinel-simulator-shared-key").encode("utf-8"),
            history=data_dir / "alerts.json",
            db_path=data_dir / "brigadist.db",
            radio_mode=os.getenv("BRIGADIST_RADIO_MODE", "udp"),
            serial_device=os.getenv("BRIGADIST_SERIAL_DEVICE", "/dev/ttyUSB0"),
            serial_baudrate=int(os.getenv("BRIGADIST_SERIAL_BAUDRATE", "115200")),
        )
        app.state.service = service
        try:
            yield
        finally:
            service.close()

    app = FastAPI(title="Sentinel Brigadist Receiver", lifespan=lifespan)

    @app.get("/health")
    def health() -> dict[str, Any]:
        return app.state.service.status()

    @app.get("/api/status")
    def status() -> dict[str, Any]:
        return app.state.service.status()

    @app.get("/api/alerts")
    def alerts() -> list[dict[str, Any]]:
        return app.state.service.snapshot()

    @app.get("/api/readings")
    def readings() -> list[dict[str, Any]]:
        return app.state.service.readings_snapshot()

    @app.post("/api/alerts/{uid}/ack")
    def ack_alert(uid: str) -> dict[str, bool]:
        if not app.state.service.acknowledge(uid):
            raise HTTPException(status_code=404, detail="Alert not found")
        return {"ok": True}

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        return HTMLResponse(content=HTML)

    return app


app = create_app()
