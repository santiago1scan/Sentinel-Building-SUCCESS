"""Monolito FastAPI del receptor del brigadista (US26 + Radar de nodos en emergencia)."""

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
<title>Sentinel · Radar Brigadista</title><style>
:root{color-scheme:dark;font-family:Inter,system-ui,-apple-system,sans-serif;background:#07110d;color:#e7f5ec}
*{box-sizing:border-box}
body{margin:0;padding:18px;background:radial-gradient(circle at top,#142e24,#07110d 62%);min-height:100vh}
header{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;border-bottom:1px solid #2b4a3c;padding-bottom:14px}
.brand{font-size:17px;font-weight:800;letter-spacing:.03em}
.live{color:#69e89c;font-weight:700;font-size:13px;display:flex;align-items:center;gap:6px}
.dot{width:9px;height:9px;border-radius:50%;background:#69e89c;box-shadow:0 0 10px #69e89c}
.stats{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0}
.pill{background:#0c1b14;border:1px solid #2f5141;border-radius:999px;padding:6px 12px;font-size:12.5px}
.pill.alert{border-color:#c94545;color:#ffd4d4;background:#261010}
.tabs{display:flex;gap:8px;margin:14px 0 16px;border-bottom:1px solid #223b30;padding-bottom:10px;flex-wrap:wrap}
.tab{background:#0c1b14;color:#a8c2b3;border:1px solid #2a483a;border-radius:10px;padding:8px 14px;font-weight:700;cursor:pointer;font-size:13px}
.tab.active{background:#183a2c;color:#e7f5ec;border-color:#53c987}
.toolbar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:16px}
.search{flex:1;min-width:210px;background:#0a1711;color:#e7f5ec;border:1px solid #2f5141;border-radius:10px;padding:10px 13px;font-size:14px}
.search:focus{outline:none;border-color:#53c987}
.chips{display:flex;gap:6px;flex-wrap:wrap}
.chip{background:#0c1b14;color:#a8c2b3;border:1px solid #2a483a;border-radius:999px;padding:7px 12px;font-size:12.5px;font-weight:600;cursor:pointer}
.chip.active{background:#2a1414;border-color:#d84a4a;color:#ffe2e2}
.chip.active.neutral{background:#153427;border-color:#53c987;color:#e7f5ec}
.radar-layout{display:grid;grid-template-columns:minmax(290px,390px) 1fr;gap:18px;align-items:start}
@media (max-width:860px){.radar-layout{grid-template-columns:1fr}}
.radar-panel{background:#0a1711;border:1px solid #2a483a;border-radius:16px;padding:16px;position:sticky;top:14px}
.radar-title{display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;font-size:13px;color:#9cb3a6;text-transform:uppercase;letter-spacing:.05em}
.radar-wrap{width:100%;max-width:340px;margin:0 auto;display:block}
.radar-note{font-size:11.5px;color:#8aa396;text-align:center;margin-top:8px;line-height:1.4}
.legend{display:flex;justify-content:center;gap:12px;flex-wrap:wrap;margin-top:10px;font-size:11.5px;color:#a8c2b3}
.legend span{display:flex;align-items:center;gap:5px}
.lg-dot{width:8px;height:8px;border-radius:50%;display:inline-block}
.sweep{transform-origin:160px 160px;animation:spin 4.5s linear infinite}
@keyframes spin{from{transform:rotate(0deg)}to{transform:rotate(360deg)}}
.blip-pulse{transform-box:fill-box;transform-origin:center;animation:blipPulse 1.4s ease-out infinite}
@keyframes blipPulse{0%{transform:scale(1);opacity:.85}100%{transform:scale(2.3);opacity:0}}
.grid{display:grid;gap:12px}
.card{border:1px solid #2f5141;background:#0c1b14;padding:15px;border-radius:14px;transition:border-color .15s,box-shadow .15s}
.card.selected{box-shadow:0 0 0 2px #53c987}
.card.critical{border-color:#d84a4a;box-shadow:0 0 22px #b9252538;animation:pulse 1.6s infinite}
.card.confirmed{border-color:#d19a3a}
.card-top{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}
.node-title{font-size:17px;font-weight:800}
.badge{font-size:11.5px;font-weight:700;border-radius:999px;padding:3px 9px;letter-spacing:.03em}
.badge.crit{background:#471414;color:#ff9b9b;border:1px solid #d84a4a}
.badge.conf{background:#3a2c12;color:#ffd480;border:1px solid #d19a3a}
.badge.norm{background:#123424;color:#82ebb0;border:1px solid #3c8f63}
.meta{color:#9cb3a6;font:12.5px ui-monospace,SFMono-Regular,Menlo,monospace}
.event{font-size:19px;font-weight:800;margin:8px 0 6px}
.signal-row{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0;font-size:12.5px}
.sig-pill{background:#09140f;border:1px solid #284738;border-radius:8px;padding:4px 9px}
.trend-up{color:#70e7a0;font-weight:700}
.trend-down{color:#ff9472;font-weight:700}
.trend-flat{color:#9cb3a6;font-weight:600}
.actions{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:10px}
button{background:#b82f2f;color:#fff;border:0;border-radius:8px;padding:9px 14px;font-weight:700;cursor:pointer;font-size:13px}
button:disabled{background:#2d4a3d;color:#9cb3a6;cursor:default}
button.sim-btn{background:#142d22;color:#cfe6d8;border:1px solid #2f5443;padding:6px 10px;font-size:12px}
button.sim-btn:hover{border-color:#53c987}
@keyframes pulse{50%{background:#261212}}
.empty{color:#9cb3a6;padding:28px;text-align:center;border:1px dashed #2f5141;border-radius:14px}
.hidden{display:none}
h2{margin:6px 0 12px;font-size:15px;color:#9cb3a6;text-transform:uppercase;letter-spacing:.04em}
.metrics-section{margin-top:20px;background:#0a1711;border:1px solid #2a483a;border-radius:16px;padding:16px}
.metrics-header{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:14px;border-bottom:1px solid #1f392d;padding-bottom:10px}
.sensor-group{margin-bottom:18px}
.sensor-group:last-child{margin-bottom:0}
.sensor-title{display:flex;align-items:center;gap:8px;font-size:14px;font-weight:800;color:#cfe6d8;margin:0 0 10px}
.charts-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:12px}
.chart-card{background:#0c1b14;border:1px solid #2b4a3c;border-radius:12px;padding:12px}
.chart-card.alert{border-color:#d84a4a;background:#190e0e}
.chart-head{display:flex;justify-content:space-between;align-items:baseline;gap:8px;margin-bottom:6px}
.chart-name{font-size:13px;font-weight:700;color:#d6ece0}
.chart-val{font-size:16px;font-weight:800;color:#69e89c;font-variant-numeric:tabular-nums}
.chart-card.alert .chart-val{color:#ff8a8a}
.chart-svg{width:100%;height:110px;display:block}
.chart-foot{display:flex;justify-content:space-between;font:11px ui-monospace,SFMono-Regular,Menlo,monospace;color:#8aa396;margin-top:4px}
</style></head><body>
<header>
  <div>
    <div class='brand'>SENTINEL · RADAR DEL BRIGADISTA</div>
    <div id='mode' class='meta'>Monolito FastAPI + SQLite · LoRa SX1262</div>
  </div>
  <div class='live'><span class='dot'></span>RADIO ACTIVA</div>
</header>

<div id='stats' class='stats'></div>

<nav class='tabs'>
  <button class='tab active' data-tab='radar' onclick="setTab('radar')">Radar de nodos</button>
  <button class='tab' data-tab='alerts' onclick="setTab('alerts')">Alertas (US25)</button>
  <button class='tab' data-tab='readings' onclick="setTab('readings')">Lecturas 30s (US24/US26)</button>
</nav>

<section id='view-radar'>
  <div class='toolbar'>
    <input id='search' class='search' type='search' placeholder='Buscar nodo, zona o evento (ej. NODE-1, ZONE-F1, HOTSPOT)...' oninput='onSearchInput()'>
    <div class='chips'>
      <button id='chip-emergency' class='chip active' onclick="setFilter('emergency')">Solo emergencia</button>
      <button id='chip-waiting' class='chip' onclick="setFilter('waiting')">Sin confirmar</button>
      <button id='chip-all' class='chip' onclick="setFilter('all')">Todos los nodos</button>
    </div>
  </div>
  <div class='radar-layout'>
    <div class='radar-panel'>
      <div class='radar-title'>
        <span>Proximidad por señal LoRa</span>
        <span id='radar-count'>0 nodos</span>
      </div>
      <svg id='radar-svg' class='radar-wrap' viewBox='0 0 320 320' aria-label='Radar de proximidad LoRa'></svg>
      <div class='legend'>
        <span><i class='lg-dot' style='background:#ff5454'></i>Emergencia</span>
        <span><i class='lg-dot' style='background:#f0b24a'></i>Confirmada</span>
        <span><i class='lg-dot' style='background:#57d98c'></i>Normal</span>
      </div>
      <div class='radar-note'>Anillos basados en RSSI suavizado y SNR (Muy cerca &gt;-65, Cerca -85, Media -105, Lejos). El ángulo es solo visual para separar nodos.</div>
    </div>
    <div>
      <div id='nodes-list' class='grid'></div>
    </div>
  </div>
  <div id='node-metrics-panel' class='metrics-section hidden'></div>
</section>

<section id='view-alerts' class='hidden'>
  <h2>Alertas inmediatas (US25)</h2>
  <div id='alerts' class='grid'></div>
</section>

<section id='view-readings' class='hidden'>
  <h2>Lecturas periódicas 30s (US24 / US26)</h2>
  <div id='readings' class='grid'></div>
</section>

<script>
const state = {
  tab: 'radar',
  filter: 'emergency',
  query: '',
  selectedNode: null,
  radioMode: 'udp',
  nodes: [],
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
  ['radar','alerts','readings'].forEach(id=>{
    document.getElementById('view-'+id).classList.toggle('hidden', id!==tab);
  });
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

function selectNode(nodeId){
  state.selectedNode = nodeId;
  renderRadar(state.nodes);
  renderNodes(state.nodes);
  loadNodeMetrics(nodeId);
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

  const stroke = isAlert ? '#ff6b6b' : '#57d98c';
  let svg = `<svg class='chart-svg' viewBox='0 0 ${W} ${H}' preserveAspectRatio='none'>`;
  if(typeof threshold === 'number'){
    const ty = yAt(threshold).toFixed(1);
    svg += `<line x1='${padL}' y1='${ty}' x2='${W - padR}' y2='${ty}' stroke='#f0b24a' stroke-width='1.2' stroke-dasharray='4 3' opacity='0.85'/>`;
  }
  if(points.length >= 2){
    const poly = points.map((p, i) => `${xAt(i).toFixed(1)},${yAt(p.v).toFixed(1)}`).join(' ');
    svg += `<polyline fill='none' stroke='${stroke}' stroke-width='2' stroke-linejoin='round' stroke-linecap='round' points='${poly}'/>`;
  }
  points.forEach((p, i) => {
    const cx = xAt(i).toFixed(1);
    const cy = yAt(p.v).toFixed(1);
    const dotColor = p.is_alert ? '#ff5454' : '#69e89c';
    svg += `<circle cx='${cx}' cy='${cy}' r='2.8' fill='${dotColor}'/>`;
  });
  svg += `</svg>`;
  return svg;
}

async function loadNodeMetrics(nodeId){
  const panel = document.getElementById('node-metrics-panel');
  if(!nodeId){
    panel.classList.add('hidden');
    return;
  }
  const data = await fetch(`/api/nodes/${nodeId}/metrics`).then(r=>r.json());
  if(!data.sensors.length && !data.rssi_series.length){
    panel.classList.remove('hidden');
    panel.innerHTML = `<div class='metrics-header'><b>Métricas crudas · ${esc(data.node_code)} (${esc(data.zone)})</b></div><div class='empty'>Sin muestras crudas todavía para este nodo.</div>`;
    return;
  }
  panel.classList.remove('hidden');
  let html = `<div class='metrics-header'>
    <div><b>Métricas crudas en vivo · ${esc(data.node_code)} (${esc(data.zone)})</b> <span class='meta'>· solo datos crudos (sin promedios)</span></div>
    <span class='meta'>Actualiza cada 2s</span>
  </div>`;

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
  panel.innerHTML = html;
}

async function ack(id){
  await fetch('/api/alerts/'+encodeURIComponent(id)+'/ack', {method:'POST'});
  load();
}

async function nudgeSignal(nodeId, currentRssi, deltaDb){
  const nextRssi = Math.max(-125, Math.min(-45, (currentRssi ?? -85) + deltaDb));
  await fetch('/api/nodes/'+nodeId+'/signal', {
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({rssi_dbm: nextRssi})
  });
  load();
}

function ringRadius(ring, rssi){
  if(typeof rssi === 'number'){
    const clamped = Math.max(-120, Math.min(-45, rssi));
    // -45 dBm -> 26px (muy cerca), -120 dBm -> 136px (lejos)
    return 26 + ((-45 - clamped) / 75) * 110;
  }
  return [34, 68, 102, 132][(ring || 3) - 1] || 102;
}

function renderRadar(nodes){
  const svg = document.getElementById('radar-svg');
  document.getElementById('radar-count').textContent = `${nodes.length} ${nodes.length===1?'nodo':'nodos'}`;
  const rings = [
    {r:36, label:'Muy cerca'},
    {r:72, label:'Cerca'},
    {r:108, label:'Media'},
    {r:142, label:'Lejos'},
  ];
  let out = `
    <defs>
      <radialGradient id='rg' cx='50%' cy='50%' r='50%'>
        <stop offset='0%' stop-color='#1d4d38' stop-opacity='0.45'/>
        <stop offset='100%' stop-color='#07110d' stop-opacity='0.95'/>
      </radialGradient>
      <linearGradient id='sw' x1='0%' y1='0%' x2='100%' y2='0%'>
        <stop offset='0%' stop-color='#53c987' stop-opacity='0'/>
        <stop offset='100%' stop-color='#53c987' stop-opacity='0.35'/>
      </linearGradient>
    </defs>
    <circle cx='160' cy='160' r='146' fill='url(#rg)' stroke='#2d5442' stroke-width='1.5'/>
    <line x1='160' y1='14' x2='160' y2='306' stroke='#1f3d2f' stroke-dasharray='3 4'/>
    <line x1='14' y1='160' x2='306' y2='160' stroke='#1f3d2f' stroke-dasharray='3 4'/>
    <g class='sweep'>
      <path d='M160,160 L160,16 A144,144 0 0,1 262,58 Z' fill='url(#sw)'/>
      <line x1='160' y1='160' x2='160' y2='16' stroke='#69e89c' stroke-opacity='0.6' stroke-width='1.5'/>
    </g>`;
  for(const rg of rings){
    out += `<circle cx='160' cy='160' r='${rg.r}' fill='none' stroke='#284c3c' stroke-width='1'/>`;
    out += `<text x='164' y='${160 - rg.r + 11}' fill='#6d8f7e' font-size='9.5' font-family='ui-monospace'>${rg.label}</text>`;
  }
  // Centro: posición del brigadista
  out += `<circle cx='160' cy='160' r='5' fill='#69e89c'/>`;

  nodes.forEach((n, idx)=>{
    // Ángulo determinista por número de nodo para que no salte al refrescar
    const angleDeg = ((n.node * 137.5) % 360) - 90;
    const rad = angleDeg * Math.PI / 180;
    const dist = ringRadius(n.proximity_ring, n.rssi_smoothed_dbm);
    const x = +(160 + Math.cos(rad) * dist).toFixed(1);
    const y = +(160 + Math.sin(rad) * dist).toFixed(1);
    const color = n.status==='EMERGENCY_WAITING' ? '#ff5454' : (n.status==='EMERGENCY_CONFIRMED' ? '#f0b24a' : '#57d98c');
    const isSel = state.selectedNode === n.node;
    out += `<g style='cursor:pointer' onclick='selectNode(${n.node})'>`;
    if(n.status==='EMERGENCY_WAITING'){
      out += `<circle class='blip-pulse' cx='${x}' cy='${y}' r='9' fill='none' stroke='${color}' stroke-width='2'/>`;
    }
    if(isSel){
      out += `<circle cx='${x}' cy='${y}' r='13' fill='none' stroke='#e7f5ec' stroke-width='1.5' stroke-dasharray='3 2'/>`;
    }
    out += `<circle cx='${x}' cy='${y}' r='7' fill='${color}' stroke='#07110d' stroke-width='1.5'/>`;
    out += `<text x='${x}' y='${y - 11}' text-anchor='middle' fill='#e7f5ec' font-size='10.5' font-weight='700'>N${n.node}</text>`;
    out += `</g>`;
  });
  svg.innerHTML = out;
}

function trendHtml(n){
  if(n.trend==='APPROACHING') return `<span class='trend-up'>▲ ${esc(n.trend_label)}</span>`;
  if(n.trend==='RECEDING') return `<span class='trend-down'>▼ ${esc(n.trend_label)}</span>`;
  return `<span class='trend-flat'>• ${esc(n.trend_label)}</span>`;
}

function renderNodes(nodes){
  const box = document.getElementById('nodes-list');
  if(!nodes.length){
    const msg = state.filter==='all'
      ? 'Sin nodos detectados por LoRa todavía.'
      : 'Sin nodos en emergencia detectados. Cambia el filtro a "Todos los nodos" para ver nodos normales.';
    box.innerHTML = `<div class='empty'>${msg}</div>`;
    return;
  }
  box.innerHTML = nodes.map(n=>{
    const cls = n.status==='EMERGENCY_WAITING' ? 'critical' : (n.status==='EMERGENCY_CONFIRMED' ? 'confirmed' : '');
    const sel = state.selectedNode===n.node ? 'selected' : '';
    const badge = n.status==='EMERGENCY_WAITING'
      ? `<span class='badge crit'>EMERGENCIA (${n.unconfirmed_alerts})</span>`
      : (n.status==='EMERGENCY_CONFIRMED'
          ? `<span class='badge conf'>CONFIRMADA</span>`
          : `<span class='badge norm'>NORMAL</span>`);
    const rssiTxt = n.rssi_smoothed_dbm !== null ? `${n.rssi_smoothed_dbm} dBm` : 'N/A';
    const snrTxt = n.snr_db !== null ? `${n.snr_db} dB` : 'N/A';
    const battV = (n.battery_mv / 1000).toFixed(2);
    const ackBtn = n.active_alert_uid && n.human_status==='WAITING'
      ? `<button onclick="ack('${esc(n.active_alert_uid)}')">CONFIRMAR RECEPCIÓN</button>`
      : (n.in_emergency ? `<button disabled>CONFIRMADO</button>` : '');
    const simBtns = state.radioMode==='udp'
      ? `<button class='sim-btn' onclick='nudgeSignal(${n.node}, ${n.rssi_smoothed_dbm ?? -85}, 8)'>+ Acercar</button>`+
        `<button class='sim-btn' onclick='nudgeSignal(${n.node}, ${n.rssi_smoothed_dbm ?? -85}, -8)'>- Alejar</button>`
      : '';
    return `<section class='card ${cls} ${sel}' onclick='selectNode(${n.node})'>
      <div class='card-top'>
        <div class='node-title'>${esc(n.node_code)} · ${esc(n.zone)}</div>
        ${badge}
      </div>
      <div class='event'>${esc(n.event)} <span class='meta'>(${n.value_scaled} / umbral ${n.threshold_scaled})</span></div>
      <div class='signal-row'>
        <span class='sig-pill'>Proximidad: <b>${esc(n.proximity_label)}</b></span>
        <span class='sig-pill'>RSSI: <b>${rssiTxt}</b> · SNR: <b>${snrTxt}</b></span>
        <span class='sig-pill'>${trendHtml(n)}</span>
      </div>
      <div class='meta'>Sensor: ${esc(n.sensor)} · Batería: ${battV} V (${n.battery_mv} mV) · Última trama: ${timeAgo(n.last_seen_at)} · seq=${n.sequence}</div>
      <div class='actions' onclick='event.stopPropagation()'>${ackBtn}${simBtns}</div>
    </section>`;
  }).join('');
}

async function load(){
  const onlyEmergency = state.filter !== 'all';
  const params = new URLSearchParams({
    only_emergency: String(onlyEmergency),
    q: state.query,
  });
  const [st, nodesRaw, al, rd] = await Promise.all([
    fetch('/api/status').then(r=>r.json()),
    fetch('/api/nodes?'+params.toString()).then(r=>r.json()),
    fetch('/api/alerts').then(r=>r.json()),
    fetch('/api/readings').then(r=>r.json()),
  ]);
  state.radioMode = st.radio_mode || 'udp';
  const nodes = state.filter==='waiting'
    ? nodesRaw.filter(n=>n.status==='EMERGENCY_WAITING')
    : nodesRaw;
  state.nodes = nodes;

  document.getElementById('mode').textContent = `Modo radio: ${state.radioMode.toUpperCase()} · Cifrado + HMAC (46B) · Radar RSSI/SNR`;
  document.getElementById('stats').innerHTML =
    `<span class="pill ${st.emergency_nodes?'alert':''}">Nodos en emergencia: <b>${st.emergency_nodes ?? 0}</b></span>`+
    `<span class="pill ${st.unconfirmed_nodes?'alert':''}">Sin confirmar: <b>${st.unconfirmed_nodes ?? 0}</b></span>`+
    `<span class="pill">Lecturas 30s: <b>${st.readings_count}</b></span>`+
    `<span class="pill">Duplicadas: <b>${st.duplicate_frames}</b></span>`+
    `<span class="pill">Rechazos HMAC: <b>${st.invalid_frames}</b></span>`;

  renderRadar(nodes);
  renderNodes(nodes);
  if(!state.selectedNode && nodes.length){
    state.selectedNode = nodes[0].node;
  }
  if(state.selectedNode){
    await loadNodeMetrics(state.selectedNode);
  } else {
    document.getElementById('node-metrics-panel').classList.add('hidden');
  }

  document.getElementById('alerts').innerHTML = al.length ? al.map(x=>
    `<section class="card ${x.human_status==='WAITING'?'critical':''}">
      <div class="meta">${esc(x.received_at)} · NODE-${x.node} (${esc(x.zone)}) · ${esc(x.sensor)} · seq=${x.sequence}</div>
      <div class="event">${esc(x.event)} (${x.value_scaled} / umbral ${x.threshold_scaled})</div>
      <p class="meta">Trama cifrada + HMAC válida · RSSI: ${x.rssi_dbm ?? 'N/A'} dBm · Batería bridge: ${x.battery_mv} mV</p>
      <button ${x.human_status!=='WAITING'?'disabled':''} onclick="ack('${esc(x.message_uid)}')">${x.human_status==='WAITING'?'CONFIRMAR RECEPCIÓN':'CONFIRMADO'}</button>
    </section>`).join('') : '<div class="empty">Sin alertas activas.</div>';

  document.getElementById('readings').innerHTML = rd.length ? rd.slice(0,20).map(x=>
    `<section class="card">
      <div class="meta">${esc(x.received_at)} · NODE-${x.node} (${esc(x.zone)}) · ${esc(x.sensor)} · seq=${x.sequence}</div>
      <div>Estado periódico: <b>${esc(x.event)}</b> · valor=${x.value_scaled} · RSSI=${x.rssi_dbm ?? 'N/A'} dBm · batería=${x.battery_mv} mV</div>
    </section>`).join('') : '<div class="empty">Sin lecturas periódicas recibidas todavía.</div>';
}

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

    @app.get("/api/nodes/{node}/metrics")
    def node_metrics(node: int, limit: int = Query(default=300, ge=10, le=1000)) -> dict[str, Any]:
        if node < 1:
            raise HTTPException(status_code=400, detail="Invalid node id")
        return app.state.service.node_metrics(node, limit=limit)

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

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        return HTMLResponse(content=HTML)

    return app


app = create_app()
