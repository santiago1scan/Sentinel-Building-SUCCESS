"""Monolito FastAPI del receptor del brigadista (US26 + Radar protagonista + Vista detalle de nodo)."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app.negocio.brigadist_service import BrigadistService


class SignalSimulationRequest(BaseModel):
    rssi_dbm: float
    snr_db: float | None = None


HTML = """<!doctype html><html lang='es'><head><meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'>
<meta name='theme-color' content='#070b14'>
<title>Sentinel · Radar Brigadista</title><style>
:root{
  color-scheme:dark;
  --midnight-950:#050811;
  --bg:#070b14;
  --surface:#0c1322;
  --surface-2:#111b2e;
  --line:#1d2b48;
  --line-strong:#334873;
  --text:#f1f5fb;
  --muted:#9aa8c4;
  --cobalt:#2563eb;
  --cobalt-bright:#3b82f6;
  --cobalt-soft:rgba(37,99,235,.16);
  --cobalt-border:rgba(59,130,246,.45);
  --lime:#c8ff00;
  --lime-hover:#d8ff47;
  --lime-soft:rgba(200,255,0,.14);
  --lime-border:rgba(200,255,0,.45);
  --on-lime:#070b14;
  --ok:#4ade80;
  --warn:#fbbf24;
  --alert:#f87171;
  --card-bg:radial-gradient(circle at 92% 8%,rgba(37,99,235,.18),transparent 48%),linear-gradient(165deg,#0c1322 0%,#070b14 100%);
  --shadow:0 14px 36px rgba(2,6,16,.55);
  font-family:'Space Grotesk',Inter,system-ui,-apple-system,'Segoe UI',sans-serif;
  background:var(--bg);
  color:var(--text);
}
*{box-sizing:border-box}
body{margin:0;padding:18px;background:radial-gradient(ellipse at 12% -6%,rgba(37,99,235,.22),transparent 38rem),radial-gradient(ellipse at 90% 4%,rgba(200,255,0,.08),transparent 30rem),var(--bg);min-height:100vh;-webkit-font-smoothing:antialiased}
.container{max-width:1080px;margin:0 auto}
header{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;padding:16px 20px;border:1px solid rgba(241,245,251,.12);border-radius:22px;background:radial-gradient(circle at 95% 0%,rgba(37,99,235,.22),transparent 52%),rgba(7,11,20,.8);backdrop-filter:blur(14px);box-shadow:var(--shadow)}
.brand-wrap{display:flex;align-items:center;gap:13px}
.brand-mark{display:grid;grid-template-columns:repeat(2,9px);grid-template-rows:repeat(2,9px);gap:4px;padding:9px;border-radius:13px;border:1px solid rgba(241,245,251,.14);background:rgba(12,19,34,.92);flex:0 0 auto}
.brand-mark span{display:block;width:9px;height:9px;border-radius:2.5px;background:var(--text)}
.brand-mark span.accent{background:var(--lime);box-shadow:0 0 10px rgba(200,255,0,.5)}
.brand{font-size:17px;font-weight:800;letter-spacing:-.01em;color:var(--text)}
.live{color:#86efac;font-weight:700;font-size:12.5px;display:inline-flex;align-items:center;gap:7px;padding:7px 13px;border-radius:999px;border:1px solid rgba(74,222,128,.35);background:rgba(12,44,29,.78);letter-spacing:.04em}
.live.offline{color:#fde68a;border-color:rgba(251,191,36,.42);background:rgba(54,39,6,.82)}
.dot{width:9px;height:9px;border-radius:50%;background:var(--ok);box-shadow:0 0 10px var(--ok)}
.live.offline .dot{background:var(--warn);box-shadow:0 0 10px var(--warn)}
.kpi-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px;margin-bottom:16px}
.kpi{background:var(--card-bg);border:1px solid var(--line);border-radius:16px;padding:14px 16px;box-shadow:var(--shadow)}
.kpi-label{font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.08em;font-weight:700}
.kpi-val{font-size:22px;font-weight:800;margin-top:6px;color:var(--text);font-variant-numeric:tabular-nums}
.kpi.alert{border-color:rgba(248,113,113,.45);background:linear-gradient(165deg,rgba(59,18,24,.72),#070b14)}
.kpi.alert .kpi-val{color:#fecaca}
.zone-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(290px,1fr));gap:14px}
.zone-nodes{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}
.filter-select{background:rgba(5,8,17,.85);color:var(--text);border:1px solid var(--line);border-radius:999px;padding:8px 14px;font-size:13px}
.filter-select:focus{outline:none;border-color:var(--lime)}
.stats{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0}
.pill{background:rgba(12,19,34,.85);border:1px solid var(--line);border-radius:999px;padding:6px 13px;font-size:12.5px;color:var(--muted)}
.pill b{color:var(--text)}
.pill.alert{border-color:rgba(248,113,113,.48);color:#fecaca;background:rgba(59,18,24,.82)}
.pill.alert b{color:#fff}
.tabs{display:inline-flex;gap:5px;margin:12px 0 18px;padding:5px;border:1px solid rgba(241,245,251,.14);border-radius:999px;background:rgba(5,8,17,.78);backdrop-filter:blur(12px);flex-wrap:wrap;max-width:100%}
.tab{background:transparent;color:var(--muted);border:1px solid transparent;border-radius:999px;padding:8px 16px;font-weight:700;cursor:pointer;font-size:13px;transition:all .15s ease}
.tab:hover{color:var(--text);background:rgba(241,245,251,.06)}
.tab.active{background:var(--lime);color:var(--on-lime);border-color:var(--lime);box-shadow:0 6px 22px rgba(200,255,0,.25)}
.toolbar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:14px}
.search{flex:1;min-width:210px;background:rgba(5,8,17,.85);color:var(--text);border:1px solid var(--line);border-radius:999px;padding:10px 16px;font-size:14px}
.search:focus{outline:none;border-color:var(--lime);box-shadow:0 0 0 3px rgba(200,255,0,.12)}
.chips{display:flex;gap:6px;flex-wrap:wrap;padding:4px;border-radius:999px;border:1px solid rgba(241,245,251,.1);background:rgba(5,8,17,.65)}
.chip{background:transparent;color:var(--muted);border:1px solid transparent;border-radius:999px;padding:7px 13px;font-size:12.5px;font-weight:700;cursor:pointer;transition:all .15s ease}
.chip:hover{color:var(--text)}
.chip.active{background:rgba(59,18,24,.92);border-color:rgba(248,113,113,.55);color:#fecaca}
.chip.active.neutral{background:var(--lime);border-color:var(--lime);color:var(--on-lime);box-shadow:0 4px 16px rgba(200,255,0,.22)}

/* Alertas arriba del radar */
.alerts-strip{display:grid;gap:10px;margin-bottom:18px}
.alert-row{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;padding:14px 16px;border-radius:16px;border:1px solid var(--line);background:var(--card-bg);box-shadow:var(--shadow)}
.alert-row.critical{border-color:rgba(248,113,113,.65);background:linear-gradient(165deg,rgba(59,18,24,.88),rgba(18,8,14,.96));box-shadow:0 0 26px rgba(248,113,113,.22);animation:pulse 1.6s infinite}
.alert-row.confirmed{border-color:rgba(251,191,36,.5);background:linear-gradient(165deg,rgba(54,39,6,.75),rgba(12,19,34,.95))}
.alert-main{display:flex;flex-direction:column;gap:4px;min-width:220px;flex:1}
.alert-title{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-weight:800;font-size:15px}
.alert-actions{display:flex;flex-wrap:wrap;gap:8px;align-items:center}

/* Panel protagonista de barras de proximidad (1D RSSI/SNR, sin dirección falsa) */
.radar-hero{background:var(--card-bg);border:1px solid var(--line);border-radius:20px;padding:20px;margin-bottom:18px;box-shadow:var(--shadow)}
.radar-title{display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;font-size:12px;font-weight:800;color:var(--lime);text-transform:uppercase;letter-spacing:.1em}
.bars-list{display:grid;gap:14px}
.bar-card{background:rgba(12,19,34,.82);border:1px solid var(--line);border-radius:16px;padding:16px 18px;cursor:pointer;transition:border-color .15s,transform .14s,box-shadow .15s}
.bar-card:hover{border-color:var(--lime-border);transform:translateY(-2px);box-shadow:0 12px 28px rgba(2,6,16,.6)}
.bar-card.critical{border-color:rgba(248,113,113,.65);background:linear-gradient(165deg,rgba(59,18,24,.78),rgba(12,19,34,.92))}
.bar-card.confirmed{border-color:rgba(251,191,36,.5);background:linear-gradient(165deg,rgba(54,39,6,.68),rgba(12,19,34,.92))}
.bar-head{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px}
.bar-node{font-size:17px;font-weight:800;display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.bar-metrics{display:flex;align-items:center;gap:10px;font-size:13px;flex-wrap:wrap}
.bar-segments{display:grid;grid-template-columns:repeat(12,1fr);gap:5px;height:26px;margin:10px 0 8px}
.bar-seg{border-radius:6px;background:rgba(17,27,46,.9);border:1px solid var(--line);transition:background .15s,box-shadow .15s}
.bar-seg.on.low{background:var(--cobalt);border-color:var(--cobalt-bright)}
.bar-seg.on.mid{background:var(--warn);border-color:#fde68a}
.bar-seg.on.high{background:var(--lime);border-color:var(--lime-hover);box-shadow:0 0 10px rgba(200,255,0,.45)}
.bar-seg.on.crit{background:var(--alert);border-color:#fecaca;box-shadow:0 0 12px rgba(248,113,113,.55)}
.bar-scale{display:flex;justify-content:space-between;font:11px ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--muted)}
.radar-note{font-size:12px;color:var(--muted);text-align:center;margin-top:14px;line-height:1.45}

/* Control de proximidad (emulador UDP) */
.prox-panel{background:var(--card-bg);border:1px solid var(--line);border-radius:18px;padding:16px 18px;margin-bottom:18px;box-shadow:var(--shadow)}
.prox-head{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:12px}
.prox-head h3{margin:0;font-size:12.5px;text-transform:uppercase;letter-spacing:.08em;color:var(--lime)}
.prox-list{display:grid;gap:10px}
.prox-item{display:grid;grid-template-columns:minmax(130px,175px) 1fr auto;gap:12px;align-items:center;padding:11px 14px;border-radius:13px;background:rgba(5,8,17,.72);border:1px solid var(--line)}
@media (max-width:720px){.prox-item{grid-template-columns:1fr}}
.prox-slider{width:100%;accent-color:var(--lime);cursor:pointer}
.prox-presets{display:flex;gap:6px;flex-wrap:wrap}

/* Detalle de nodo (solo al entrar a un nodo) */
.detail-bar{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:14px}
.back-btn{background:rgba(17,27,46,.85);color:var(--text);border:1px solid var(--line-strong);border-radius:999px;padding:8px 16px;font-weight:700;cursor:pointer;font-size:13px}
.back-btn:hover{border-color:var(--lime-border);color:var(--lime);background:var(--lime-soft)}

.grid{display:grid;gap:12px}
.card{border:1px solid var(--line);background:var(--card-bg);padding:16px 18px;border-radius:18px;box-shadow:var(--shadow)}
.card.critical{border-color:rgba(248,113,113,.65);background:linear-gradient(165deg,rgba(59,18,24,.84),rgba(12,19,34,.96));box-shadow:0 0 24px rgba(248,113,113,.22);animation:pulse 1.6s infinite}
.card.confirmed{border-color:rgba(251,191,36,.52)}
.card-top{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}
.node-title{font-size:18px;font-weight:800}
.badge{font-size:11px;font-weight:800;border-radius:999px;padding:3px 10px;letter-spacing:.05em}
.badge.crit{background:rgba(59,18,24,.92);color:#fecaca;border:1px solid rgba(248,113,113,.55)}
.badge.conf{background:rgba(54,39,6,.9);color:#fde68a;border:1px solid rgba(251,191,36,.5)}
.badge.norm{background:rgba(12,44,29,.88);color:#86efac;border:1px solid rgba(74,222,128,.45)}
.meta{color:var(--muted);font:12.5px ui-monospace,SFMono-Regular,Menlo,monospace}
.event{font-size:19px;font-weight:800;margin:8px 0 6px}
.signal-row{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0;font-size:12.5px}
.sig-pill{background:rgba(5,8,17,.75);border:1px solid var(--line);border-radius:999px;padding:4px 10px;color:var(--muted)}
.sig-pill b{color:var(--text)}
.trend-up{color:var(--lime);font-weight:700}
.trend-down{color:#fca5a5;font-weight:700}
.trend-flat{color:var(--muted);font-weight:600}
.actions{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:10px}
button{background:#dc2626;color:#fff;border:1px solid rgba(248,113,113,.55);border-radius:999px;padding:9px 16px;font-weight:700;cursor:pointer;font-size:13px;transition:transform .12s ease,filter .12s ease,border-color .12s ease}
button:hover:not(:disabled){transform:translateY(-1px);filter:brightness(1.08)}
button:disabled{background:rgba(17,27,46,.85);border-color:var(--line);color:var(--muted);cursor:default}
button.open-btn{background:var(--lime);color:var(--on-lime);border:1px solid var(--lime);box-shadow:0 6px 20px rgba(200,255,0,.22)}
button.open-btn:hover{background:var(--lime-hover);border-color:var(--lime-hover)}
button.sim-btn{background:rgba(17,27,46,.88);color:var(--text);border:1px solid var(--line-strong);padding:6px 12px;font-size:12px}
button.sim-btn:hover{border-color:var(--cobalt-bright);background:var(--cobalt-soft)}
@keyframes pulse{50%{box-shadow:0 0 32px rgba(248,113,113,.38)}}
.empty{color:var(--muted);padding:26px;text-align:center;border:1px dashed var(--line-strong);border-radius:16px;background:rgba(5,8,17,.45)}
.hidden{display:none}
h2{margin:6px 0 12px;font-size:13.5px;color:var(--lime);text-transform:uppercase;letter-spacing:.1em;font-weight:800}
.metrics-section{margin-top:14px;background:var(--card-bg);border:1px solid var(--line);border-radius:20px;padding:18px;box-shadow:var(--shadow)}
.metrics-header{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:14px;border-bottom:1px solid var(--line);padding-bottom:10px}
.sensor-group{margin-bottom:18px}
.sensor-group:last-child{margin-bottom:0}
.sensor-title{display:flex;align-items:center;gap:8px;font-size:14px;font-weight:800;color:var(--text);margin:0 0 10px}
.charts-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:12px}
.chart-card{background:rgba(5,8,17,.78);border:1px solid var(--line);border-radius:14px;padding:13px}
.chart-card.alert{border-color:rgba(248,113,113,.6);background:rgba(59,18,24,.35)}
.chart-head{display:flex;justify-content:space-between;align-items:baseline;gap:8px;margin-bottom:6px}
.chart-name{font-size:13px;font-weight:700;color:var(--text)}
.chart-val{font-size:16px;font-weight:800;color:var(--lime);font-variant-numeric:tabular-nums}
.chart-card.alert .chart-val{color:#fecaca}
.chart-svg{width:100%;height:110px;display:block}
.chart-foot{display:flex;justify-content:space-between;font:11px ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--muted);margin-top:4px}
.map-card{background:rgba(5,8,17,.78);border:1px solid var(--line);border-radius:14px;padding:14px;margin-bottom:16px}
.map-svg{width:100%;max-width:460px;height:auto;display:block;border-radius:10px;background:var(--midnight-950);border:1px solid var(--line)}
@media (max-width:640px){.tabs{border-radius:18px}}
</style></head><body>
<div class='container'>
<header>
  <div class='brand-wrap'>
    <div class='brand-mark' aria-hidden='true'><span></span><span></span><span></span><span class='accent'></span></div>
    <div>
      <div class='brand'>SENTINEL · RADAR DEL BRIGADISTA</div>
      <div id='mode' class='meta'>Monolito FastAPI + SQLite · LoRa SX1262</div>
    </div>
  </div>
  <div id='live-indicator' class='live'><span class='dot'></span><span id='live-text'>RADIO ACTIVA</span></div>
</header>

<div id='stats' class='stats'></div>

<nav class='tabs'>
  <button class='tab active' data-tab='radar' onclick="setTab('radar')">Proximidad</button>
  <button class='tab' data-tab='zones' onclick="setTab('zones')">Estadísticas y Zonas (US27/US28)</button>
  <button class='tab' data-tab='alerts' onclick="setTab('alerts')">Historial Alertas (US25)</button>
  <button class='tab' data-tab='readings' onclick="setTab('readings')">Lecturas crudas (US24/US26)</button>
</nav>

<!-- VISTA PRINCIPAL DEL RADAR -->
<section id='view-radar'>
  <div id='radar-home'>
    <div class='toolbar'>
      <input id='search' class='search' type='search' placeholder='Buscar nodo, zona o evento (ej. NODE-1, ZONE-F1, HOTSPOT)...' oninput='onSearchInput()'>
      <div class='chips'>
        <button id='chip-emergency' class='chip active' onclick="setFilter('emergency')">Solo emergencia</button>
        <button id='chip-waiting' class='chip' onclick="setFilter('waiting')">Sin confirmar</button>
        <button id='chip-all' class='chip' onclick="setFilter('all')">Todos los nodos</button>
      </div>
    </div>

    <!-- 1. Alertas / nodos activos ARRIBA del radar -->
    <div id='alerts-above' class='alerts-strip'></div>

    <!-- 2. Barras de proximidad LoRa (protagonista central) -->
    <div class='radar-hero'>
      <div class='radar-title'>
        <span>Proximidad por señal LoRa (toca un nodo para entrar)</span>
        <span id='radar-count'>0 nodos</span>
      </div>
      <div id='proximity-bars' class='bars-list'></div>
      <div class='radar-note'>Intensidad relativa por RSSI/SNR (sin dirección X/Y). Haz clic en cualquier barra para ver el mapa esquemático real del piso y las gráficas crudas.</div>
    </div>

    <!-- 3. Control de cercanía / lejanía (modo emulador UDP) -->
    <div id='prox-panel' class='prox-panel hidden'>
      <div class='prox-head'>
        <h3>Control de cercanía / lejanía (Emulador UDP)</h3>
        <span class='meta'>Desliza para acercar o alejar cada nodo en el radar</span>
      </div>
      <div id='prox-list' class='prox-list'></div>
    </div>
  </div>

  <!-- VISTA DETALLE DEL NODO (solo al entrar a un nodo) -->
  <div id='radar-detail' class='hidden'>
    <div class='detail-bar'>
      <button class='back-btn' onclick='closeNodeDetail()'>← Volver a proximidad</button>
      <div style='display:flex;align-items:center;gap:8px;flex-wrap:wrap'>
        <select id='detail-window' class='filter-select' onchange='onDetailWindowChange()' aria-label='Rango de tiempo'>
          <option value=''>Todo el historial</option>
          <option value='15'>Últimos 15 min</option>
          <option value='60'>Última 1 hora</option>
          <option value='360'>Últimas 6 horas</option>
          <option value='1440'>Últimas 24 horas</option>
        </select>
        <span id='detail-meta' class='meta'></span>
      </div>
    </div>
    <div id='detail-summary'></div>
    <div id='node-metrics-panel' class='metrics-section'></div>
  </div>
</section>

<section id='view-zones' class='hidden'>
  <h2>Estadísticas de red y estado por zona (US27 / US28)</h2>
  <div id='stats-alerts-banner'></div>
  <div class='toolbar'>
    <select id='stats-zone' class='filter-select' onchange='onStatsFilterChange()' aria-label='Filtrar por zona'>
      <option value=''>Todas las zonas</option>
    </select>
    <select id='stats-window' class='filter-select' onchange='onStatsFilterChange()' aria-label='Filtrar por rango de tiempo'>
      <option value=''>Todo el historial</option>
      <option value='15'>Últimos 15 min</option>
      <option value='60'>Última 1 hora</option>
      <option value='360'>Últimas 6 horas</option>
      <option value='1440'>Últimas 24 horas</option>
    </select>
    <input id='stats-from' type='datetime-local' class='filter-select' aria-label='Fecha inicio' onchange='onStatsFilterChange()'>
    <input id='stats-to' type='datetime-local' class='filter-select' aria-label='Fecha fin' onchange='onStatsFilterChange()'>
  </div>
  <div id='stats-date-error' role='alert' class='meta' style='color:#ff6b6b;margin-bottom:8px'></div>
  <div id='net-kpis' class='kpi-grid'></div>
  <div id='zones-grid' class='zone-grid'></div>
</section>

<section id='view-alerts' class='hidden'>
  <h2>Alertas inmediatas (US25)</h2>
  <div id='alerts' class='grid'></div>
</section>

<section id='view-readings' class='hidden'>
  <h2>Lecturas crudas recibidas por LoRa</h2>
  <div id='readings' class='grid'></div>
</section>
</div>

<script>
const CACHE_KEY = 'sentinel_brigadist_cache_v1';
const state = {
  tab: 'radar',
  filter: 'emergency',
  query: '',
  openedNode: null,
  detailMinutes: '',
  statsZone: '',
  statsMinutes: '',
  radioMode: 'udp',
  nodes: [],
  draggingSlider: false,
};

function esc(v){return String(v ?? '').replace(/[&<>]/g,s=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[s]))}

function timeAgo(iso){
  if(!iso) return '-';
  const diff = Math.max(0, Math.floor((Date.now() - Date.parse(iso)) / 1000));
  if(diff < 60) return `hace ${diff}s`;
  if(diff < 3600) return `hace ${Math.floor(diff/60)}m`;
  return `hace ${Math.floor(diff/3600)}h`;
}

function setTab(tab){
  state.tab = tab;
  document.querySelectorAll('.tab').forEach(b=>b.classList.toggle('active', b.dataset.tab===tab));
  ['radar','zones','alerts','readings'].forEach(id=>{
    document.getElementById('view-'+id).classList.toggle('hidden', id!==tab);
  });
}

function onStatsFilterChange(){
  state.statsZone = document.getElementById('stats-zone').value || '';
  state.statsMinutes = document.getElementById('stats-window').value || '';
  load();
}

function onDetailWindowChange(){
  state.detailMinutes = document.getElementById('detail-window').value || '';
  if(state.openedNode) loadNodeMetrics(state.openedNode);
}

function openNodeFromZone(nodeId){
  setTab('radar');
  openNodeDetail(nodeId);
}

function setFilter(f){
  state.filter = f;
  document.getElementById('chip-emergency').className = 'chip' + (f==='emergency'?' active':'');
  document.getElementById('chip-waiting').className = 'chip' + (f==='waiting'?' active':'');
  document.getElementById('chip-all').className = 'chip' + (f==='all'?' active neutral':'');
  load();
}

function onSearchInput(){
  state.query = document.getElementById('search').value || '';
  load();
}

function openNodeDetail(nodeId){
  state.openedNode = nodeId;
  document.getElementById('radar-home').classList.add('hidden');
  document.getElementById('radar-detail').classList.remove('hidden');
  renderNodeDetailSummary();
  loadNodeMetrics(nodeId);
}

function closeNodeDetail(){
  state.openedNode = null;
  document.getElementById('radar-detail').classList.add('hidden');
  document.getElementById('radar-home').classList.remove('hidden');
}

async function ack(id){
  await fetch('/api/alerts/'+encodeURIComponent(id)+'/ack', {method:'POST'});
  load();
}

async function setNodeRssi(nodeId, rssiDbm){
  const val = Math.max(-125, Math.min(-45, Number(rssiDbm)));
  await fetch('/api/nodes/'+nodeId+'/signal', {
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({rssi_dbm: val})
  });
  load();
}

function trendHtml(n){
  if(n.trend==='APPROACHING') return `<span class='trend-up'>▲ ${esc(n.trend_label)}</span>`;
  if(n.trend==='RECEDING') return `<span class='trend-down'>▼ ${esc(n.trend_label)}</span>`;
  return `<span class='trend-flat'>• ${esc(n.trend_label)}</span>`;
}

function proximityLevel(rssi){
  if(typeof rssi !== 'number') return 4;
  const clamped = Math.max(-120, Math.min(-48, rssi));
  return Math.max(1, Math.min(12, Math.round(((clamped + 120) / 72) * 11) + 1));
}

function renderRadar(nodes){
  const box = document.getElementById('proximity-bars');
  document.getElementById('radar-count').textContent = `${nodes.length} ${nodes.length===1?'nodo':'nodos'}`;
  if(!nodes.length){
    box.innerHTML = `<div class='empty'>Esperando señal LoRa de nodos…</div>`;
    return;
  }
  box.innerHTML = nodes.map(n=>{
    const rssi = typeof n.rssi_dbm === 'number' ? n.rssi_dbm : n.rssi_smoothed_dbm;
    const activeSegs = proximityLevel(rssi);
    const cls = n.status==='EMERGENCY_WAITING' ? 'critical' : (n.status==='EMERGENCY_CONFIRMED' ? 'confirmed' : '');
    const segTone = n.in_emergency ? 'crit' : (activeSegs >= 9 ? 'high' : (activeSegs >= 5 ? 'mid' : 'low'));
    let segs = '';
    for(let i = 1; i <= 12; i++){
      segs += `<div class='bar-seg ${i <= activeSegs ? 'on ' + segTone : ''}'></div>`;
    }
    const badge = n.status==='EMERGENCY_WAITING'
      ? `<span class='badge crit'>EMERGENCIA</span>`
      : (n.status==='EMERGENCY_CONFIRMED'
          ? `<span class='badge conf'>CONFIRMADA</span>`
          : `<span class='badge norm'>NORMAL</span>`);
    const rssiTxt = typeof rssi === 'number' ? `${rssi} dBm` : 'N/A';
    const snrTxt = typeof n.snr_db === 'number' ? `${n.snr_db} dB` : 'N/A';
    return `<div class='bar-card ${cls}' onclick='openNodeDetail(${n.node})'>
      <div class='bar-head'>
        <div class='bar-node'>${esc(n.node_code)} · ${esc(n.zone)} ${badge}</div>
        <div class='bar-metrics'>
          <span class='sig-pill'><b>${esc(n.proximity_label)}</b></span>
          <span class='sig-pill'>RSSI: <b>${rssiTxt}</b> · SNR: <b>${snrTxt}</b></span>
          <span>${trendHtml(n)}</span>
        </div>
      </div>
      <div class='bar-segments' role='meter' aria-valuemin='1' aria-valuemax='12' aria-valuenow='${activeSegs}'>${segs}</div>
      <div class='bar-scale'>
        <span>Lejos (-120 dBm)</span>
        <span>Media (-95)</span>
        <span>Cerca (-75)</span>
        <span>Muy cerca (-48 dBm)</span>
      </div>
    </div>`;
  }).join('');
}

function renderAlertsAbove(nodes){
  const box = document.getElementById('alerts-above');
  if(!nodes.length){
    const msg = state.filter==='all'
      ? 'Sin nodos detectados por LoRa todavía.'
      : 'Sin nodos en emergencia detectados. Cambia a "Todos los nodos" si quieres ver nodos normales.';
    box.innerHTML = `<div class='empty'>${msg}</div>`;
    return;
  }
  box.innerHTML = nodes.map(n=>{
    const cls = n.status==='EMERGENCY_WAITING' ? 'critical' : (n.status==='EMERGENCY_CONFIRMED' ? 'confirmed' : '');
    const badge = n.status==='EMERGENCY_WAITING'
      ? `<span class='badge crit'>EMERGENCIA (${n.unconfirmed_alerts})</span>`
      : (n.status==='EMERGENCY_CONFIRMED'
          ? `<span class='badge conf'>CONFIRMADA</span>`
          : `<span class='badge norm'>NORMAL</span>`);
    const rssiTxt = n.rssi_smoothed_dbm !== null ? `${n.rssi_smoothed_dbm} dBm` : 'N/A';
    const ackBtn = n.active_alert_uid && n.human_status==='WAITING'
      ? `<button onclick="ack('${esc(n.active_alert_uid)}')">CONFIRMAR</button>`
      : '';
    return `<div class='alert-row ${cls}'>
      <div class='alert-main'>
        <div class='alert-title'>
          <span>${esc(n.node_code)} · ${esc(n.zone)}</span>
          ${badge}
          <span class='sig-pill'>${esc(n.proximity_label)} (${rssiTxt})</span>
          <span>${trendHtml(n)}</span>
        </div>
        <div class='meta'>${esc(n.event)} · Sensor ${esc(n.sensor)} · ${timeAgo(n.last_seen_at)} · Batería ${(n.battery_mv/1000).toFixed(2)} V</div>
      </div>
      <div class='alert-actions'>
        ${ackBtn}
        <button class='open-btn' onclick='openNodeDetail(${n.node})'>Entrar al nodo →</button>
      </div>
    </div>`;
  }).join('');
}

function renderProximityControls(nodes){
  const panel = document.getElementById('prox-panel');
  const list = document.getElementById('prox-list');
  if(state.radioMode !== 'udp' || !nodes.length){
    panel.classList.add('hidden');
    return;
  }
  if(state.draggingSlider) return;
  panel.classList.remove('hidden');
  list.innerHTML = nodes.map(n=>{
    const cur = Math.round(n.rssi_dbm ?? n.rssi_smoothed_dbm ?? -85);
    return `<div class='prox-item'>
      <div>
        <b>${esc(n.node_code)}</b> <span id='prox-val-${n.node}' class='meta'>(${cur} dBm)</span>
        <div class='meta'>${esc(n.proximity_label)} · ${trendHtml(n)}</div>
      </div>
      <input class='prox-slider' type='range' min='-120' max='-48' step='1' value='${cur}'
        onpointerdown='state.draggingSlider=true'
        oninput="document.getElementById('prox-val-${n.node}').textContent='('+this.value+' dBm)'"
        onchange='state.draggingSlider=false;setNodeRssi(${n.node}, this.value)'
        onpointerup='state.draggingSlider=false'
        aria-label='Proximidad ${esc(n.node_code)}'>
      <div class='prox-presets'>
        <button class='sim-btn' onclick='setNodeRssi(${n.node}, -56)'>Muy cerca</button>
        <button class='sim-btn' onclick='setNodeRssi(${n.node}, -75)'>Cerca</button>
        <button class='sim-btn' onclick='setNodeRssi(${n.node}, -95)'>Media</button>
        <button class='sim-btn' onclick='setNodeRssi(${n.node}, -114)'>Lejos</button>
      </div>
    </div>`;
  }).join('');
}

function renderNodeDetailSummary(){
  if(!state.openedNode) return;
  const n = state.nodes.find(x => x.node === state.openedNode);
  const box = document.getElementById('detail-summary');
  const meta = document.getElementById('detail-meta');
  if(!n){
    box.innerHTML = '';
    meta.textContent = `NODE-${state.openedNode}`;
    return;
  }
  meta.textContent = `${n.node_code} · ${n.zone} · Última trama ${timeAgo(n.last_seen_at)}`;
  const cls = n.status==='EMERGENCY_WAITING' ? 'critical' : (n.status==='EMERGENCY_CONFIRMED' ? 'confirmed' : '');
  const ackBtn = n.active_alert_uid && n.human_status==='WAITING'
    ? `<button onclick="ack('${esc(n.active_alert_uid)}')">CONFIRMAR RECEPCIÓN</button>`
    : (n.in_emergency ? `<button disabled>CONFIRMADO</button>` : '');
  const cur = Math.round(n.rssi_smoothed_dbm ?? -85);
  const simBar = state.radioMode==='udp'
    ? `<div class='actions'>
        <span class='meta'>Proximidad emulador:</span>
        <button class='sim-btn' onclick='setNodeRssi(${n.node}, ${Math.min(-45, cur + 10)})'>+ Acercar</button>
        <button class='sim-btn' onclick='setNodeRssi(${n.node}, ${Math.max(-125, cur - 10)})'>- Alejar</button>
      </div>`
    : '';
  box.innerHTML = `<section class='card ${cls}'>
    <div class='card-top'>
      <div class='node-title'>${esc(n.node_code)} · ${esc(n.zone)}</div>
      <span class='sig-pill'>Proximidad: <b>${esc(n.proximity_label)}</b> (${n.rssi_smoothed_dbm ?? 'N/A'} dBm) · ${trendHtml(n)}</span>
    </div>
    <div class='event'>${esc(n.event)}</div>
    <div class='meta'>Sensor: ${esc(n.sensor)} · Batería: ${(n.battery_mv/1000).toFixed(2)} V · SNR: ${n.snr_db ?? 'N/A'} dB</div>
    <div class='actions'>${ackBtn}</div>
    ${simBar}
  </section>`;
}

function buildLineSvg(points, threshold, unit, isAlert){
  const W = 260, H = 105, padL = 6, padR = 6, padT = 10, padB = 10;
  const vals = points.map(p => p.v);
  if(typeof threshold === 'number') vals.push(threshold);
  let minV = Math.min(...vals);
  let maxV = Math.max(...vals);
  if(maxV - minV < 1e-6){ minV -= 1; maxV += 1; }
  else { const m = (maxV - minV) * 0.12; minV -= m; maxV += m; }
  const xAt = (i) => points.length <= 1 ? W / 2 : padL + (i / (points.length - 1)) * (W - padL - padR);
  const yAt = (v) => padT + (1 - (v - minV) / (maxV - minV)) * (H - padT - padB);

  const stroke = isAlert ? '#f87171' : '#3b82f6';
  let svg = `<svg class='chart-svg' viewBox='0 0 ${W} ${H}' preserveAspectRatio='none'>`;
  if(typeof threshold === 'number'){
    const ty = yAt(threshold).toFixed(1);
    svg += `<line x1='${padL}' y1='${ty}' x2='${W - padR}' y2='${ty}' stroke='#fbbf24' stroke-width='1.2' stroke-dasharray='4 3' opacity='0.85'/>`;
  }
  if(points.length >= 2){
    const poly = points.map((p, i) => `${xAt(i).toFixed(1)},${yAt(p.v).toFixed(1)}`).join(' ');
    svg += `<polyline fill='none' stroke='${stroke}' stroke-width='2.2' stroke-linejoin='round' stroke-linecap='round' points='${poly}'/>`;
  }
  points.forEach((p, i) => {
    const cx = xAt(i).toFixed(1);
    const cy = yAt(p.v).toFixed(1);
    const dotColor = p.is_alert ? '#f87171' : '#c8ff00';
    svg += `<circle cx='${cx}' cy='${cy}' r='2.8' fill='${dotColor}'/>`;
  });
  svg += `</svg>`;
  return svg;
}

function buildSchematicMapSvg(m, inEmergency){
  const cell = 12;
  const W = m.map_w * cell;
  const H = m.map_h * cell;
  let svg = `<svg class='map-svg' viewBox='0 0 ${W} ${H}' aria-label='Mapa esquemático LoRa'>`;
  svg += `<rect x='0' y='0' width='${W}' height='${H}' fill='#050811'/>`;
  for(let c = 1; c < m.grid_cols; c++){
    const gx = (c / m.grid_cols) * W;
    svg += `<line x1='${gx}' y1='0' x2='${gx}' y2='${H}' stroke='#1d2b48' stroke-width='1' stroke-dasharray='3 3'/>`;
  }
  for(let r = 1; r < m.grid_rows; r++){
    const gy = (r / m.grid_rows) * H;
    svg += `<line x1='0' y1='${gy}' x2='${W}' y2='${gy}' stroke='#1d2b48' stroke-width='1' stroke-dasharray='3 3'/>`;
  }
  (m.rows || []).forEach((rowStr, y) => {
    for(let x = 0; x < rowStr.length; x++){
      if(rowStr[x] === '1'){
        svg += `<rect x='${x * cell}' y='${y * cell}' width='${cell}' height='${cell}' fill='#9aa8c4' opacity='0.88'/>`;
      }
    }
  });
  const zx = (m.zone_x / m.grid_cols) * W;
  const zy = (m.zone_y / m.grid_rows) * H;
  const zw = (m.zone_w / m.grid_cols) * W;
  const zh = (m.zone_h / m.grid_rows) * H;
  const fill = inEmergency ? 'rgba(248,113,113,0.34)' : 'rgba(200,255,0,0.22)';
  const stroke = inEmergency ? '#f87171' : '#c8ff00';
  svg += `<rect x='${zx}' y='${zy}' width='${zw}' height='${zh}' fill='${fill}' stroke='${stroke}' stroke-width='2.5'/>`;
  svg += `<text x='${zx + 6}' y='${zy + 16}' fill='#ffffff' font-size='11' font-weight='800' font-family='ui-monospace'>${esc(m.node_code)} · ${esc(m.zone)}</text>`;
  svg += `</svg>`;
  return svg;
}

async function loadNodeMetrics(nodeId){
  const panel = document.getElementById('node-metrics-panel');
  if(!nodeId) return;
  const mq = state.detailMinutes ? `?minutes=${encodeURIComponent(state.detailMinutes)}` : '';
  const [data, mapData] = await Promise.all([
    fetch(`/api/nodes/${nodeId}/metrics${mq}`).then(r=>r.json()),
    fetch(`/api/nodes/${nodeId}/map`).then(r=>r.json()),
  ]);
  const nodeObj = state.nodes.find(n => n.node === nodeId);
  const inEmergency = Boolean(nodeObj && nodeObj.in_emergency);
  let html = `<div class='metrics-header'>
    <div><b>Detalle y métricas crudas · ${esc(data.node_code)} (${esc(data.zone)})</b> <span class='meta'>· solo datos crudos</span></div>
    <span class='meta'>Actualiza cada 2s</span>
  </div>`;

  if(mapData && mapData.has_map){
    const pct = Math.min(100, Math.round((mapData.received_chunks / Math.max(1, mapData.total_chunks)) * 100));
    html += `<div class='map-card'>
      <div class='chart-head'>
        <span class='chart-name'>Mapa esquemático por LoRa (${mapData.map_w}×${mapData.map_h} bits · 96 B)</span>
        <span class='meta'>${mapData.complete ? 'Completo ✓' : `Recibiendo ${pct}%`} · Grilla ${mapData.grid_cols}×${mapData.grid_rows}</span>
      </div>
      ${buildSchematicMapSvg(mapData, inEmergency)}
    </div>`;
  }

  if(data.rssi_series.length){
    const rssiPts = data.rssi_series.map(p => ({v: p.rssi_dbm, is_alert: p.rssi_dbm < -105}));
    const lastRssi = rssiPts[rssiPts.length - 1].v;
    html += `<div class='sensor-group'>
      <div class='sensor-title'>Señal de radio LoRa (Proximidad)</div>
      <div class='charts-grid'>
        <div class='chart-card'>
          <div class='chart-head'><span class='chart-name'>RSSI</span><span class='chart-val'>${lastRssi} dBm</span></div>
          ${buildLineSvg(rssiPts, -85, 'dBm', false)}
          <div class='chart-foot'><span>Umbral cerca: -85 dBm</span><span>${rssiPts.length} muestras</span></div>
        </div>
      </div>
    </div>`;
  }

  for(const s of data.sensors){
    const badge = s.has_alert ? `<span class='badge crit'>FUERA DE RANGO</span>` : `<span class='badge norm'>NORMAL</span>`;
    html += `<div class='sensor-group'>
      <div class='sensor-title'>${esc(s.sensor)} ${badge}</div>
      <div class='charts-grid'>`;
    for(const m of s.metrics){
      const pts = m.points.slice(-40);
      const minVal = Math.min(...pts.map(p => p.v));
      const maxVal = Math.max(...pts.map(p => p.v));
      html += `<div class='chart-card ${m.in_alert ? 'alert' : ''}'>
        <div class='chart-head'>
          <span class='chart-name'>${esc(m.metric_label)}</span>
          <span class='chart-val'>${m.latest_value} ${esc(m.unit)}</span>
        </div>
        ${buildLineSvg(pts, m.threshold, m.unit, m.in_alert)}
        <div class='chart-foot'>
          <span>Min ${minVal} · Max ${maxVal} ${esc(m.unit)}</span>
          <span>Umbral: ${m.threshold} ${esc(m.unit)} · ${pts.length} pts</span>
        </div>
      </div>`;
    }
    html += `</div></div>`;
  }
  if(!data.sensors.length && !data.rssi_series.length && !(mapData && mapData.has_map)){
    html += `<div class='empty'>Sin muestras crudas todavía para este nodo.</div>`;
  }
  panel.innerHTML = html;
}

function renderZonesStats(net){
  if(!net) return;
  const sel = document.getElementById('stats-zone');
  const prev = sel.value;
  const opts = ['<option value="">Todas las zonas</option>'].concat(
    (net.zones_available || []).map(z => `<option value="${esc(z)}"${z===prev?' selected':''}>${esc(z)}</option>`)
  );
  sel.innerHTML = opts.join('');
  sel.value = prev;

  document.getElementById('net-kpis').innerHTML =
    `<div class='kpi'><div class='kpi-label'>Nodos activos</div><div class='kpi-val'>${net.active_nodes ?? 0}</div></div>`+
    `<div class='kpi'><div class='kpi-label'>Paquetes LoRa</div><div class='kpi-val'>${net.total_packets}</div></div>`+
    `<div class='kpi ${net.unconfirmed_alerts?'alert':''}'><div class='kpi-label'>Alertas sin confirmar</div><div class='kpi-val'>${net.unconfirmed_alerts}</div></div>`+
    `<div class='kpi'><div class='kpi-label'>Lecturas crudas</div><div class='kpi-val'>${net.readings_count}</div></div>`+
    `<div class='kpi'><div class='kpi-label'>RSSI promedio</div><div class='kpi-val'>${net.avg_rssi_dbm !== null ? net.avg_rssi_dbm + ' dBm' : '—'}</div></div>`+
    `<div class='kpi'><div class='kpi-label'>SNR promedio</div><div class='kpi-val'>${net.avg_snr_db !== null ? net.avg_snr_db + ' dB' : '—'}</div></div>`;

  const grid = document.getElementById('zones-grid');
  if(!net.zones || !net.zones.length){
    const msg = net.empty_zone_message || (state.statsZone ? 'No nodes in this zone' : 'Sin tráfico registrado para los filtros seleccionados.');
    grid.innerHTML = `<div class='empty'>${esc(msg)}</div>`;
    return;
  }
  grid.innerHTML = net.zones.map(z=>{
    const cls = z.status==='EMERGENCY_WAITING' ? 'critical' : (z.status==='EMERGENCY_CONFIRMED' ? 'confirmed' : '');
    const badge = z.status==='EMERGENCY_WAITING'
      ? `<span class='badge crit'>EMERGENCIA (${z.unconfirmed_alerts})</span>`
      : (z.status==='EMERGENCY_CONFIRMED'
          ? `<span class='badge conf'>CONFIRMADA</span>`
          : `<span class='badge norm'>NORMAL</span>`);
    const nodeBtns = z.nodes.map(n=>
      `<button class='sim-btn' onclick='openNodeFromZone(${n.node})'>${esc(n.node_code)} · ${esc(n.last_metric_label || n.event)}: ${n.last_value ?? '—'} ${esc(n.last_unit || '')} · ${esc((n.last_seen_at || '').slice(11, 19))}</button>`
    ).join('');
    return `<section class='card ${cls}'>
      <div class='card-top'><div class='node-title'>${esc(z.zone)}</div>${badge}</div>
      <div class='meta' style='margin-top:6px'>Nodos: ${z.nodes_count} · Paquetes: ${z.packets_count} · RSSI medio: ${z.avg_rssi_dbm ?? '—'} dBm · SNR medio: ${z.avg_snr_db ?? '—'} dB</div>
      <div class='zone-nodes'>${nodeBtns}</div>
    </section>`;
  }).join('');
}

function applySnapshot(st, nodesRaw, al, rd, net, isOfflineCache, savedAt){
  const liveEl = document.getElementById('live-indicator');
  const liveTxt = document.getElementById('live-text');
  liveEl.classList.toggle('offline', Boolean(isOfflineCache));
  const cacheTime = savedAt ? ' · ' + new Date(savedAt).toLocaleTimeString() : '';
  liveTxt.textContent = isOfflineCache ? ('MODO CACHÉ OFFLINE' + cacheTime) : 'RADIO ACTIVA';

  const statsBanner = document.getElementById('stats-alerts-banner');
  if (statsBanner) {
    const waiting = (al || []).filter(a => a.human_status === 'WAITING');
    statsBanner.innerHTML = waiting.length
      ? waiting.slice(0, 3).map(a => `<div class='card critical' style='margin-bottom:8px'><b>ALERTA ACTIVA</b> · ${esc(a.zone)} · NODE-${a.node} · ${esc(a.event)} · ${esc(a.received_at)}</div>`).join('')
      : '';
  }

  state.radioMode = st.radio_mode || 'udp';
  const nodes = state.filter==='waiting'
    ? nodesRaw.filter(n=>n.status==='EMERGENCY_WAITING')
    : nodesRaw;
  state.nodes = nodes;

  document.getElementById('mode').textContent = `Modo radio: ${state.radioMode.toUpperCase()} · Cifrado + HMAC (46B) · Proximidad RSSI/SNR`;
  document.getElementById('stats').innerHTML =
    `<span class="pill ${st.emergency_nodes?'alert':''}">Nodos en emergencia: <b>${st.emergency_nodes ?? 0}</b></span>`+
    `<span class="pill ${st.unconfirmed_nodes?'alert':''}">Sin confirmar: <b>${st.unconfirmed_nodes ?? 0}</b></span>`+
    `<span class="pill">Lecturas crudas: <b>${st.readings_count}</b></span>`+
    `<span class="pill">Duplicadas: <b>${st.duplicate_frames}</b></span>`+
    `<span class="pill">Rechazos HMAC: <b>${st.invalid_frames}</b></span>`;

  renderAlertsAbove(nodes);
  renderRadar(nodes);
  renderProximityControls(nodes);
  renderZonesStats(net);

  document.getElementById('alerts').innerHTML = al.length ? al.map(x=>
    `<section class="card ${x.human_status==='WAITING'?'critical':''}">
      <div class="meta">${esc(x.received_at)} · NODE-${x.node} (${esc(x.zone)}) · ${esc(x.sensor)} · seq=${x.sequence}</div>
      <div class="event">${esc(x.event)} (${x.value_real ?? x.value_scaled} ${esc(x.unit || '')} / umbral ${x.threshold_real ?? x.threshold_scaled})</div>
      <p class="meta">Trama cifrada + HMAC válida · RSSI: ${x.rssi_dbm ?? 'N/A'} dBm · Batería bridge: ${x.battery_mv} mV</p>
      <button ${x.human_status!=='WAITING'?'disabled':''} onclick="ack('${esc(x.message_uid)}')">${x.human_status==='WAITING'?'CONFIRMAR RECEPCIÓN':'CONFIRMADO'}</button>
    </section>`).join('') : '<div class="empty">Sin alertas activas.</div>';

  document.getElementById('readings').innerHTML = rd.length ? rd.slice(0,25).map(x=>
    `<section class="card">
      <div class="meta">${esc(x.received_at)} · NODE-${x.node} (${esc(x.zone)}) · ${esc(x.sensor)} · ${esc(x.metric_label || '')} · seq=${x.sequence}</div>
      <div>Dato crudo: <b>${x.value_real ?? x.value_scaled} ${esc(x.unit || '')}</b> · RSSI=${x.rssi_dbm ?? 'N/A'} dBm · batería=${x.battery_mv} mV</div>
    </section>`).join('') : '<div class="empty">Sin lecturas crudas recibidas todavía.</div>';
}

async function load(){
  const onlyEmergency = state.filter !== 'all';
  const params = new URLSearchParams({
    only_emergency: String(onlyEmergency),
    q: state.query,
  });
  const statsParams = new URLSearchParams();
  if(state.statsZone) statsParams.set('zone', state.statsZone);
  if(state.statsMinutes) statsParams.set('minutes', state.statsMinutes);
  const fromEl = document.getElementById('stats-from');
  const toEl = document.getElementById('stats-to');
  const dateErrEl = document.getElementById('stats-date-error');
  const fromVal = fromEl && fromEl.value ? new Date(fromEl.value).toISOString() : '';
  const toVal = toEl && toEl.value ? new Date(toEl.value).toISOString() : '';
  if (fromVal && toVal && new Date(toVal) < new Date(fromVal)) {
    if (dateErrEl) dateErrEl.textContent = 'La fecha final no puede ser anterior a la fecha inicial.';
    return;
  }
  if (dateErrEl) dateErrEl.textContent = '';
  if (fromVal) statsParams.set('from_ts', fromVal);
  if (toVal) statsParams.set('to_ts', toVal);

  try {
    const [st, nodesRaw, al, rd, net] = await Promise.all([
      fetch('/api/status').then(r=>r.json()),
      fetch('/api/nodes?'+params.toString()).then(r=>r.json()),
      fetch('/api/alerts').then(r=>r.json()),
      fetch('/api/readings').then(r=>r.json()),
      fetch('/api/stats?'+statsParams.toString()).then(r=>r.json()),
    ]);
    try {
      localStorage.setItem(CACHE_KEY, JSON.stringify({st, nodesRaw, al, rd, net, savedAt: Date.now()}));
    } catch (_) {}
    applySnapshot(st, nodesRaw, al, rd, net, false, Date.now());
    if(state.openedNode){
      renderNodeDetailSummary();
      await loadNodeMetrics(state.openedNode);
    }
  } catch (_) {
    try {
      const cached = JSON.parse(localStorage.getItem(CACHE_KEY) || 'null');
      if(cached) applySnapshot(cached.st, cached.nodesRaw, cached.al, cached.rd, cached.net, true, cached.savedAt);
    } catch (_) {}
  }
}

if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/sw.js').catch(() => {});
}
window.addEventListener('online', load);
window.addEventListener('offline', load);

load();
setInterval(load, 2000);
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

    @app.get("/api/nodes")
    def nodes(
        only_emergency: bool = Query(default=True),
        q: str = Query(default=""),
    ) -> list[dict[str, Any]]:
        return app.state.service.radar_nodes(only_emergency=only_emergency, query=q)

    @app.get("/api/stats")
    def stats(
        zone: str = Query(default=""),
        minutes: int | None = Query(default=None, ge=1, le=10080),
        from_ts: str | None = Query(default=None),
        to_ts: str | None = Query(default=None),
    ) -> dict[str, Any]:
        try:
            return app.state.service.network_stats(
                zone=zone,
                minutes=minutes,
                from_ts=from_ts,
                to_ts=to_ts,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/nodes/{node}/metrics")
    def node_metrics(
        node: int,
        limit: int = Query(default=300, ge=10, le=1000),
        minutes: int | None = Query(default=None, ge=1, le=10080),
    ) -> dict[str, Any]:
        if node < 1:
            raise HTTPException(status_code=400, detail="Invalid node id")
        return app.state.service.node_metrics(node, limit=limit, minutes=minutes)

    @app.get("/api/nodes/{node}/map")
    def node_map(node: int) -> dict[str, Any]:
        if node < 1:
            raise HTTPException(status_code=400, detail="Invalid node id")
        return app.state.service.node_map(node)

    @app.post("/api/nodes/{node}/signal")
    def set_node_signal(node: int, body: SignalSimulationRequest) -> dict[str, Any]:
        if node < 1:
            raise HTTPException(status_code=400, detail="Invalid node id")
        return app.state.service.set_simulated_signal(
            node,
            body.rssi_dbm,
            body.snr_db,
        )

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

    @app.get("/sw.js")
    def service_worker() -> HTMLResponse:
        sw_js = (
            "const CACHE='sentinel-brigadist-v2';"
            "self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(['/']))));"
            "self.addEventListener('fetch',e=>{"
            "if(e.request.method!=='GET')return;"
            "e.respondWith(fetch(e.request).then(r=>{const cl=r.clone();caches.open(CACHE).then(c=>c.put(e.request,cl));return r;}).catch(()=>caches.match(e.request)));"
            "});"
        )
        return HTMLResponse(content=sw_js, media_type="application/javascript")

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        return HTMLResponse(content=HTML)

    return app


app = create_app()
