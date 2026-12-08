"""Servicio de negocio del receptor del brigadista (US24, US25, US26, NFR03).

Autentica y descifra tramas LoRa (ALERT y READING), descarta duplicados por
message_uid y (node, sequence), persiste en SQLite local y responde RADIO_ACK / HUMAN_ACK.
"""

from __future__ import annotations

import random
import threading
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.core.lora_protocol import (
    ALERT,
    EVENT_NAMES,
    HUMAN_ACK,
    MAP_CHUNK,
    MAP_META,
    RADIO_ACK,
    READING,
    SENSOR_NAMES,
    SENSORS,
    LoRaFrame,
    acknowledgment,
    decode,
    decode_envelope,
    encode,
    resolve_metric_meta,
    unpack_map_chunk,
    unpack_map_meta,
    unscale_metric_value,
)
from app.core.time_utils import utc_now
from app.datos.canales.lora_channel import LoRaReceiverChannel
from app.datos.canales.lora_serial import LoRaSerialChannel
from app.datos.repositorios.local_history import LocalHistory
from app.datos.repositorios.sqlite_repo import BrigadistSqliteRepo

ZONE_BY_NODE = {1: "ZONE-F1", 2: "ZONE-F2", 3: "ZONE-F3"}
_DEFAULT_RSSI_BY_NODE = {1: -74.0, 2: -92.0, 3: -108.0}
_SIGNAL_WINDOW = 5
_TREND_THRESHOLD_DB = 2.0

PROXIMITY_BANDS = (
    ("MUY_CERCA", "Muy cerca", 1),
    ("CERCA", "Cerca", 2),
    ("MEDIO", "Media", 3),
    ("LEJOS", "Lejos", 4),
)


def classify_proximity(rssi_dbm: float | None, snr_db: float | None) -> tuple[str, str, int]:
    """Clasifica la proximidad relativa en anillos a partir de RSSI (dBm) y SNR (dB)."""
    if rssi_dbm is None:
        return ("MEDIO", "Media", 3)
    if snr_db is not None and snr_db < 0.0:
        return ("LEJOS", "Lejos", 4)
    if rssi_dbm > -65.0:
        return ("MUY_CERCA", "Muy cerca", 1)
    if rssi_dbm >= -85.0:
        return ("CERCA", "Cerca", 2)
    if rssi_dbm >= -105.0:
        return ("MEDIO", "Media", 3)
    return ("LEJOS", "Lejos", 4)


def compute_signal_trend(samples: list[float]) -> tuple[float | None, str, str]:
    """Calcula RSSI suavizado (promedio móvil) y tendencia (acercándose / alejándose)."""
    if not samples:
        return None, "STABLE", "Estable"
    recent = samples[-_SIGNAL_WINDOW:]
    smoothed = round(sum(recent) / len(recent), 1)
    if len(recent) < 2:
        return smoothed, "STABLE", "Estable"
    prev_avg = sum(recent[:-1]) / len(recent[:-1])
    delta = recent[-1] - prev_avg
    if delta >= _TREND_THRESHOLD_DB:
        return smoothed, "APPROACHING", "Acercándose"
    if delta <= -_TREND_THRESHOLD_DB:
        return smoothed, "RECEDING", "Alejándose"
    return smoothed, "STABLE", "Estable"


class BrigadistService:
    """Autentica, persiste y confirma alertas y lecturas periódicas de 30 s."""

    def __init__(
        self,
        host: str,
        port: int,
        key: bytes,
        history: Path,
        *,
        db_path: Path | None = None,
        radio_mode: str = "udp",
        serial_device: str = "/dev/ttyUSB0",
        serial_baudrate: int = 115200,
        max_packets: int | None = None,
    ) -> None:
        self.key = key
        self.radio_mode = radio_mode.strip().lower()
        self.history = LocalHistory(history)
        resolved_db = db_path or history.with_suffix(".db")
        resolved_max = max_packets if max_packets is not None else 1000
        self.repo = BrigadistSqliteRepo(resolved_db, max_packets=resolved_max)
        self.alerts: dict[str, dict[str, Any]] = {}
        self.readings: dict[str, dict[str, Any]] = {}
        self.sources: dict[str, tuple[str, int]] = {}
        self.frames: dict[str, Any] = {}
        self._signal_history: dict[int, deque[float]] = {}
        self._rssi_timeline: dict[int, deque[dict[str, Any]]] = {}
        self._simulated_signals: dict[int, tuple[float, float]] = {}
        self.lock = threading.RLock()
        self.invalid_frames = 0
        self.duplicate_frames = 0

        if self.radio_mode == "serial":
            self.channel: Any = LoRaSerialChannel(serial_device, serial_baudrate, self._receive)
        elif self.radio_mode == "udp":
            self.channel = LoRaReceiverChannel(host, port, self._receive)
        else:
            raise ValueError(f"BRIGADIST_RADIO_MODE no soportado: {radio_mode}")

    def _resolve_signal(
        self,
        node: int,
        rssi_dbm: float | None,
        snr_db: float | None,
    ) -> tuple[float, float]:
        if rssi_dbm is not None:
            resolved_snr = snr_db if snr_db is not None else round(max(-10.0, min(12.0, (rssi_dbm + 115.0) * 0.25)), 1)
            return round(float(rssi_dbm), 1), round(float(resolved_snr), 1)
        if node in self._simulated_signals:
            base_rssi, base_snr = self._simulated_signals[node]
            return round(base_rssi, 1), round(base_snr, 1)
        base_rssi = _DEFAULT_RSSI_BY_NODE.get(node, -88.0)
        sim_rssi = round(base_rssi + random.uniform(-2.0, 2.0), 1)
        sim_snr = round(max(-6.0, min(11.0, (sim_rssi + 112.0) * 0.22 + random.uniform(-0.8, 0.8))), 1)
        return sim_rssi, sim_snr

    def set_simulated_signal(
        self,
        node: int,
        rssi_dbm: float,
        snr_db: float | None = None,
    ) -> dict[str, Any]:
        """Ajusta la señal simulada (RSSI/SNR) de un nodo en modo emulador para probar el radar."""
        clamped_rssi = round(max(-130.0, min(-30.0, float(rssi_dbm))), 1)
        if snr_db is None:
            resolved_snr = round(max(-10.0, min(12.0, (clamped_rssi + 112.0) * 0.22)), 1)
        else:
            resolved_snr = round(max(-20.0, min(20.0, float(snr_db))), 1)
        now_iso = utc_now()
        with self.lock:
            hist = self._signal_history.setdefault(node, deque(maxlen=_SIGNAL_WINDOW))
            prev_val = hist[-1] if hist else None
            # En modo simulado conservamos solo la muestra previa + la nueva para que la tendencia sea
            # exacta y el valor activo refleje de inmediato lo que eligió el usuario (sin inercia de 4 muestras viejas).
            hist.clear()
            if prev_val is not None:
                hist.append(prev_val)
            hist.append(clamped_rssi)
            self._simulated_signals[node] = (clamped_rssi, resolved_snr)

            timeline = self._rssi_timeline.setdefault(node, deque(maxlen=60))
            timeline.append({"t": now_iso, "rssi_dbm": clamped_rssi, "snr_db": resolved_snr})

            _, trend, trend_label = compute_signal_trend(list(hist))
            band, label, ring = classify_proximity(clamped_rssi, resolved_snr)
        return {
            "node": node,
            "rssi_dbm": clamped_rssi,
            "rssi_smoothed_dbm": clamped_rssi,
            "snr_db": resolved_snr,
            "proximity_band": band,
            "proximity_label": label,
            "proximity_ring": ring,
            "trend": trend,
            "trend_label": trend_label,
        }

    def _receive(
        self,
        packet: bytes,
        source: tuple[str, int],
        *,
        rssi_dbm: float | None = None,
        snr_db: float | None = None,
    ) -> bytes | None:
        try:
            kind, msg_uid, plaintext = decode_envelope(packet, self.key)
        except ValueError as exc:
            with self.lock:
                self.invalid_frames += 1
            self.repo.log_security_error(utc_now(), f"{source[0]}:{source[1]}", str(exc))
            return None

        if kind == MAP_META:
            meta = unpack_map_meta(plaintext)
            self.repo.save_map_meta(meta, utc_now())
            ack_frame = LoRaFrame(RADIO_ACK, msg_uid, meta["node"], 0, 0, 0, 0, 0, 0, 0)
            return encode(ack_frame, self.key)

        if kind == MAP_CHUNK:
            chunk = unpack_map_chunk(plaintext)
            self.repo.save_map_chunk(chunk["node"], chunk["chunk_index"], chunk["data"], utc_now())
            ack_frame = LoRaFrame(RADIO_ACK, msg_uid, chunk["node"], 0, 0, 0, 0, 0, 0, 0)
            return encode(ack_frame, self.key)

        if kind not in (ALERT, READING):
            return None

        frame = decode(packet, self.key)

        with self.lock:
            resolved_rssi, resolved_snr = self._resolve_signal(frame.node, rssi_dbm, snr_db)
            hist = self._signal_history.setdefault(frame.node, deque(maxlen=_SIGNAL_WINDOW))
            hist.append(resolved_rssi)
            timeline = self._rssi_timeline.setdefault(frame.node, deque(maxlen=60))
            timeline.append({"t": utc_now(), "rssi_dbm": resolved_rssi, "snr_db": resolved_snr})

        metric_id, metric_meta = resolve_metric_meta(frame.sensor, frame.metric)
        value_real = unscale_metric_value(frame.sensor, metric_id, frame.value_scaled)
        threshold_real = unscale_metric_value(frame.sensor, metric_id, frame.threshold_scaled)

        kind_label = "ALERT" if frame.frame_type == ALERT else "READING"
        record = {
            "message_uid": frame.message_uid,
            "frame_type": kind_label,
            "node": frame.node,
            "zone": ZONE_BY_NODE.get(frame.node, f"ZONE-F{frame.node}"),
            "sensor": SENSOR_NAMES.get(frame.sensor, "UNKNOWN"),
            "event": EVENT_NAMES.get(frame.event, "UNKNOWN"),
            "sequence": frame.sequence,
            "timestamp": frame.timestamp,
            "value_scaled": frame.value_scaled,
            "threshold_scaled": frame.threshold_scaled,
            "battery_mv": frame.battery_mv,
            "received_at": utc_now(),
            "radio_status": "RADIO_RECEIVED",
            "human_status": "WAITING" if frame.frame_type == ALERT else "N/A",
            "acknowledged_at": None,
            "rssi_dbm": resolved_rssi,
            "snr_db": resolved_snr,
            "metric_id": metric_id,
            "metric_key": metric_meta["key"],
            "metric_label": metric_meta["label"],
            "unit": metric_meta["unit"],
            "value_real": value_real,
            "threshold_real": threshold_real,
        }

        with self.lock:
            inserted = self.repo.save_packet(record)
            if self.repo.last_evicted_uid:
                self.readings.pop(self.repo.last_evicted_uid, None)
            if not inserted:
                if self.repo.last_rejection_reason == "duplicate":
                    self.duplicate_frames += 1
                    # Si llega repetida una alerta ya conocida, devolvemos RADIO_ACK sin duplicar registro.
                    return encode(acknowledgment(frame, RADIO_ACK), self.key)
                return None

            if frame.frame_type == ALERT:
                self.alerts[frame.message_uid] = record
                self.sources[frame.message_uid] = source
                self.frames[frame.message_uid] = frame
                self._persist()
            else:
                self.readings[frame.message_uid] = record

        return encode(acknowledgment(frame, RADIO_ACK), self.key)

    def acknowledge(self, uid: str) -> bool:
        with self.lock:
            now = utc_now()
            updated = self.repo.mark_human_ack(uid, now)
            if not updated and uid not in self.alerts:
                return False
            if uid in self.alerts:
                self.alerts[uid]["human_status"] = "HUMAN_ACKNOWLEDGED"
                self.alerts[uid]["acknowledged_at"] = now
            if uid in self.frames and uid in self.sources:
                packet = encode(acknowledgment(self.frames[uid], HUMAN_ACK), self.key)
                self.channel.send(packet, self.sources[uid])
            self._persist()
            return True

    def radar_nodes(self, *, only_emergency: bool = True, query: str = "") -> list[dict[str, Any]]:
        """Agrupa paquetes por nodo para la vista tipo radar con proximidad RSSI/SNR y tendencia."""
        packets = self.repo.list_recent_packets(limit=500)
        by_node: dict[int, list[dict[str, Any]]] = {}
        for pkt in packets:
            by_node.setdefault(int(pkt["node"]), []).append(pkt)

        needle = query.strip().lower()
        nodes: list[dict[str, Any]] = []
        with self.lock:
            for node_id, node_pkts in by_node.items():
                # node_pkts viene ordenado del más reciente al más antiguo.
                latest = node_pkts[0]
                alerts = [p for p in node_pkts if p["frame_type"] == "ALERT"]
                waiting_alerts = [p for p in alerts if p["human_status"] == "WAITING"]
                latest_alert = alerts[0] if alerts else None

                in_emergency = bool(alerts)
                if waiting_alerts:
                    node_status = "EMERGENCY_WAITING"
                    priority_rank = 0
                elif in_emergency:
                    node_status = "EMERGENCY_CONFIRMED"
                    priority_rank = 1
                else:
                    node_status = "NORMAL"
                    priority_rank = 2

                # Señal: prioriza historial en memoria (incluye simulaciones activas) o paquetes en SQLite.
                mem_samples = list(self._signal_history.get(node_id, ()))
                db_samples = [
                    float(p["rssi_dbm"])
                    for p in reversed(node_pkts[:_SIGNAL_WINDOW])
                    if p.get("rssi_dbm") is not None
                ]
                samples = mem_samples if mem_samples else db_samples
                latest_rssi = samples[-1] if samples else latest.get("rssi_dbm")
                sim_override = self._simulated_signals.get(node_id)
                latest_snr = (
                    sim_override[1]
                    if sim_override is not None
                    else latest.get("snr_db")
                )

                smoothed_rssi, trend, trend_label = compute_signal_trend(samples)
                # Si hay señal simulada activa, usamos su valor exacto en el radar y slider.
                effective_rssi = sim_override[0] if sim_override is not None else smoothed_rssi
                band, band_label, ring = classify_proximity(effective_rssi, latest_snr)

                active_ref = latest_alert or latest
                item = {
                    "node": node_id,
                    "node_code": f"NODE-{node_id}",
                    "zone": latest["zone"],
                    "status": node_status,
                    "in_emergency": in_emergency,
                    "unconfirmed_alerts": len(waiting_alerts),
                    "total_alerts": len(alerts),
                    "active_alert_uid": (
                        waiting_alerts[0]["message_uid"]
                        if waiting_alerts
                        else (latest_alert["message_uid"] if latest_alert else None)
                    ),
                    "human_status": (
                        waiting_alerts[0]["human_status"]
                        if waiting_alerts
                        else (latest_alert["human_status"] if latest_alert else "N/A")
                    ),
                    "event": active_ref["event"],
                    "sensor": active_ref["sensor"],
                    "value_scaled": active_ref["value_scaled"],
                    "threshold_scaled": active_ref["threshold_scaled"],
                    "battery_mv": latest["battery_mv"],
                    "last_seen_at": latest["received_at"],
                    "sequence": latest["sequence"],
                    "rssi_dbm": effective_rssi if sim_override is not None else latest_rssi,
                    "rssi_smoothed_dbm": effective_rssi,
                    "snr_db": latest_snr,
                    "proximity_band": band,
                    "proximity_label": band_label,
                    "proximity_ring": ring,
                    "trend": trend,
                    "trend_label": trend_label,
                    "_priority_rank": priority_rank,
                }

                if only_emergency and not in_emergency:
                    continue
                if needle:
                    haystack = " ".join(
                        str(item[k])
                        for k in ("node_code", "zone", "event", "sensor", "proximity_label", "status")
                    ).lower()
                    if needle not in haystack:
                        continue
                nodes.append(item)

        nodes.sort(
            key=lambda n: (
                n["_priority_rank"],
                -(n["rssi_smoothed_dbm"] if n["rssi_smoothed_dbm"] is not None else -999.0),
                n["node"],
            )
        )
        for n in nodes:
            n.pop("_priority_rank", None)
        return nodes

    @staticmethod
    def _within_minutes(iso_ts: str | None, minutes: int | None) -> bool:
        if minutes is None or minutes <= 0:
            return True
        if not iso_ts:
            return False
        try:
            dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            cutoff = datetime.now(timezone.utc) - timedelta(minutes=minutes)
            return dt >= cutoff
        except ValueError:
            return True

    @staticmethod
    def _parse_iso(value: str) -> datetime:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt

    def network_stats(
        self,
        *,
        zone: str = "",
        minutes: int | None = None,
        from_ts: str | None = None,
        to_ts: str | None = None,
    ) -> dict[str, Any]:
        """Estadísticas de red y estado de nodos por zona filtrables por zona y tiempo (US27/US28)."""
        from_dt = self._parse_iso(from_ts) if from_ts else None
        to_dt = self._parse_iso(to_ts) if to_ts else None
        if from_dt is not None and to_dt is not None and to_dt < from_dt:
            raise ValueError("Invalid date range: end date must be after start date")

        all_packets = self.repo.list_recent_packets(limit=1000)
        zones_available = sorted({str(p["zone"]) for p in all_packets if p.get("zone")})
        zone_filter = zone.strip().upper()

        def _in_range(raw_ts: str | None) -> bool:
            if from_dt is not None or to_dt is not None:
                if not raw_ts:
                    return False
                try:
                    dt = self._parse_iso(raw_ts)
                except ValueError:
                    return False
                if from_dt is not None and dt < from_dt:
                    return False
                if to_dt is not None and dt > to_dt:
                    return False
                return True
            return self._within_minutes(raw_ts, minutes)

        filtered = [
            p for p in all_packets
            if _in_range(p.get("received_at"))
            and (not zone_filter or str(p.get("zone", "")).upper() == zone_filter)
        ]

        rssi_vals = [float(p["rssi_dbm"]) for p in filtered if p.get("rssi_dbm") is not None]
        snr_vals = [float(p["snr_db"]) for p in filtered if p.get("snr_db") is not None]
        alerts_list = [p for p in filtered if p["frame_type"] == "ALERT"]
        readings_list = [p for p in filtered if p["frame_type"] == "READING"]
        unconfirmed_total = sum(1 for p in alerts_list if p.get("human_status") == "WAITING")

        # Agrupación por zona y por nodo dentro de cada zona.
        by_zone: dict[str, list[dict[str, Any]]] = {}
        for pkt in filtered:
            by_zone.setdefault(str(pkt["zone"]), []).append(pkt)

        zones_summary: list[dict[str, Any]] = []
        for z_name in sorted(by_zone.keys()):
            z_pkts = by_zone[z_name]
            z_rssi = [float(p["rssi_dbm"]) for p in z_pkts if p.get("rssi_dbm") is not None]
            z_snr = [float(p["snr_db"]) for p in z_pkts if p.get("snr_db") is not None]
            by_node: dict[int, list[dict[str, Any]]] = {}
            for pkt in z_pkts:
                by_node.setdefault(int(pkt["node"]), []).append(pkt)

            zone_nodes: list[dict[str, Any]] = []
            z_unconfirmed = 0
            z_emergency_nodes = 0
            for nid in sorted(by_node.keys()):
                npkts = by_node[nid]
                latest = npkts[0]
                nalerts = [p for p in npkts if p["frame_type"] == "ALERT"]
                nwait = [p for p in nalerts if p.get("human_status") == "WAITING"]
                if nwait:
                    nst = "EMERGENCY_WAITING"
                    z_emergency_nodes += 1
                    z_unconfirmed += len(nwait)
                elif nalerts:
                    nst = "EMERGENCY_CONFIRMED"
                    z_emergency_nodes += 1
                else:
                    nst = "NORMAL"
                ref = nalerts[0] if nalerts else latest
                zone_nodes.append({
                    "node": nid,
                    "node_code": f"NODE-{nid}",
                    "status": nst,
                    "event": ref["event"],
                    "sensor": ref["sensor"],
                    "battery_mv": latest["battery_mv"],
                    "rssi_dbm": latest.get("rssi_dbm"),
                    "last_value": latest["value_real"] if latest.get("value_real") is not None else latest["value_scaled"],
                    "last_unit": latest.get("unit") or "",
                    "last_metric_label": latest.get("metric_label") or latest["sensor"],
                    "last_seen_at": latest["received_at"],
                })

            z_status = (
                "EMERGENCY_WAITING"
                if z_unconfirmed > 0
                else ("EMERGENCY_CONFIRMED" if z_emergency_nodes > 0 else "NORMAL")
            )
            zones_summary.append({
                "zone": z_name,
                "status": z_status,
                "nodes_count": len(zone_nodes),
                "emergency_nodes": z_emergency_nodes,
                "unconfirmed_alerts": z_unconfirmed,
                "packets_count": len(z_pkts),
                "avg_rssi_dbm": round(sum(z_rssi) / len(z_rssi), 1) if z_rssi else None,
                "avg_snr_db": round(sum(z_snr) / len(z_snr), 1) if z_snr else None,
                "nodes": zone_nodes,
            })

        zones_summary.sort(
            key=lambda z: (
                0 if z["status"] == "EMERGENCY_WAITING" else (1 if z["status"] == "EMERGENCY_CONFIRMED" else 2),
                z["zone"],
            )
        )

        counts = self.repo.counts()
        active_nodes = len({int(p["node"]) for p in filtered})
        return {
            "zone_filter": zone_filter or None,
            "window_minutes": minutes,
            "from_ts": from_ts,
            "to_ts": to_ts,
            "zones_available": zones_available,
            "active_nodes": active_nodes,
            "total_packets": len(filtered),
            "alerts_count": len(alerts_list),
            "readings_count": len(readings_list),
            "unconfirmed_alerts": unconfirmed_total,
            "avg_rssi_dbm": round(sum(rssi_vals) / len(rssi_vals), 1) if rssi_vals else None,
            "avg_snr_db": round(sum(snr_vals) / len(snr_vals), 1) if snr_vals else None,
            "duplicate_frames": self.duplicate_frames,
            "invalid_frames": counts["invalid_frames"],
            "empty_zone_message": "No nodes in this zone" if (zone_filter and not zones_summary) else None,
            "zones": zones_summary,
        }

    def node_metrics(self, node: int, limit: int = 300, minutes: int | None = None) -> dict[str, Any]:
        """Agrupa datos crudos de un nodo por sensor y por métrica (como SensorMetrics del frontend)."""
        packets = [
            p for p in self.repo.list_node_packets(node, limit=limit)
            if self._within_minutes(p.get("received_at"), minutes)
        ]
        sensors_map: dict[str, dict[str, dict[str, Any]]] = {}
        rssi_series: list[dict[str, Any]] = []

        for pkt in packets:
            sensor_name = pkt["sensor"]
            sensor_id = SENSORS.get(sensor_name, 1)
            raw_mid = int(pkt.get("metric_id") or 0)
            metric_id, meta = resolve_metric_meta(sensor_id, raw_mid)
            metric_key = pkt.get("metric_key") or meta["key"]
            metric_label = pkt.get("metric_label") or meta["label"]
            unit = pkt.get("unit") or meta["unit"]
            val_real = (
                float(pkt["value_real"])
                if pkt.get("value_real") is not None
                else unscale_metric_value(sensor_id, metric_id, int(pkt["value_scaled"]))
            )
            thr_real = (
                float(pkt["threshold_real"])
                if pkt.get("threshold_real") is not None
                else unscale_metric_value(sensor_id, metric_id, int(pkt["threshold_scaled"]))
            )
            is_alert = pkt["frame_type"] == "ALERT"

            by_metric = sensors_map.setdefault(sensor_name, {})
            if metric_key not in by_metric:
                by_metric[metric_key] = {
                    "metric_id": metric_id,
                    "metric_key": metric_key,
                    "metric_label": metric_label,
                    "unit": unit,
                    "threshold": thr_real,
                    "alert_below": bool(meta["alert_below"]),
                    "in_alert": False,
                    "latest_value": val_real,
                    "latest_at": pkt["received_at"],
                    "points": [],
                }
            entry = by_metric[metric_key]
            entry["latest_value"] = val_real
            entry["latest_at"] = pkt["received_at"]
            entry["threshold"] = thr_real
            if is_alert and pkt.get("human_status") == "WAITING":
                entry["in_alert"] = True
            entry["points"].append(
                {
                    "t": pkt["received_at"],
                    "v": val_real,
                    "is_alert": is_alert,
                    "seq": pkt["sequence"],
                }
            )

            if pkt.get("rssi_dbm") is not None:
                rssi_series.append(
                    {
                        "t": pkt["received_at"],
                        "rssi_dbm": float(pkt["rssi_dbm"]),
                        "snr_db": float(pkt["snr_db"]) if pkt.get("snr_db") is not None else None,
                    }
                )

        sensors_list: list[dict[str, Any]] = []
        for sensor_name, metrics_dict in sensors_map.items():
            metrics_list = sorted(
                metrics_dict.values(),
                key=lambda m: (0 if m["in_alert"] else 1, m["metric_id"]),
            )
            has_alert = any(m["in_alert"] for m in metrics_list)
            sensors_list.append(
                {
                    "sensor": sensor_name,
                    "has_alert": has_alert,
                    "metrics": metrics_list,
                }
            )
        sensors_list.sort(key=lambda s: (0 if s["has_alert"] else 1, SENSORS.get(s["sensor"], 99)))

        with self.lock:
            live_timeline = list(self._rssi_timeline.get(node, ()))
        final_rssi_series = live_timeline if live_timeline else rssi_series[-60:]

        return {
            "node": node,
            "node_code": f"NODE-{node}",
            "zone": ZONE_BY_NODE.get(node, f"ZONE-F{node}"),
            "sensors": sensors_list,
            "rssi_series": final_rssi_series[-60:],
        }

    def node_map(self, node: int) -> dict[str, Any]:
        """Devuelve la matriz esquemática de paredes (32x24) y la zona recibida por LoRa."""
        row = self.repo.get_node_map(node)
        if row is None:
            return {"has_map": False, "node": node, "node_code": f"NODE-{node}"}
        map_w = int(row["map_w"])
        map_h = int(row["map_h"])
        total_chunks = int(row["total_chunks"])
        mask = int(row["chunks_mask"])
        received_chunks = bin(mask).count("1")
        bitmap = bytes(row["bitmap_blob"])
        rows: list[str] = []
        for y in range(map_h):
            line_chars: list[str] = []
            for x in range(map_w):
                idx = y * map_w + x
                byte_idx = idx // 8
                bit = (bitmap[byte_idx] >> (7 - (idx % 8))) & 1 if byte_idx < len(bitmap) else 0
                line_chars.append("1" if bit else "0")
            rows.append("".join(line_chars))
        return {
            "has_map": True,
            "node": node,
            "node_code": f"NODE-{node}",
            "zone": ZONE_BY_NODE.get(node, f"ZONE-F{node}"),
            "floor_id": int(row["floor_id"]),
            "grid_cols": int(row["grid_cols"]),
            "grid_rows": int(row["grid_rows"]),
            "zone_x": int(row["zone_x"]),
            "zone_y": int(row["zone_y"]),
            "zone_w": int(row["zone_w"]),
            "zone_h": int(row["zone_h"]),
            "map_w": map_w,
            "map_h": map_h,
            "total_chunks": total_chunks,
            "received_chunks": received_chunks,
            "complete": received_chunks >= total_chunks,
            "rows": rows,
            "updated_at": row["updated_at"],
        }

    def snapshot(self) -> list[dict[str, Any]]:
        return self.repo.list_by_type("ALERT", limit=100)

    def readings_snapshot(self) -> list[dict[str, Any]]:
        return self.repo.list_by_type("READING", limit=200)

    def status(self) -> dict[str, Any]:
        counts = self.repo.counts()
        emergency = self.radar_nodes(only_emergency=True)
        return {
            "status": "ok",
            "radio_mode": self.radio_mode,
            "alerts_count": counts["alerts"],
            "readings_count": counts["readings"],
            "invalid_frames": counts["invalid_frames"],
            "duplicate_frames": self.duplicate_frames,
            "storage_warnings": self.repo.storage_warnings,
            "evicted_readings": self.repo.evicted_readings,
            "emergency_nodes": len(emergency),
            "unconfirmed_nodes": sum(1 for n in emergency if n["status"] == "EMERGENCY_WAITING"),
        }

    def _persist(self) -> None:
        self.history.save(self.snapshot())

    def close(self) -> None:
        self.channel.close()
        self.repo.close()
