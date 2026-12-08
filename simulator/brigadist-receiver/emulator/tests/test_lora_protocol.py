import struct
import tempfile
import unittest
import uuid
from pathlib import Path

from app.core.lora_protocol import (
    ALERT,
    MAP_CHUNK_DATA_BYTES,
    READING,
    LoRaFrame,
    decode,
    encode,
    encode_map_chunk,
    encode_map_meta,
)
from app.negocio.brigadist_service import (
    BrigadistService,
    classify_proximity,
    compute_signal_trend,
)


class LoRaProtocolAndReceiverTest(unittest.TestCase):
    def test_binary_frame_is_46_bytes_encrypted_and_authenticated(self) -> None:
        key = b"field-test-key"
        frame1 = LoRaFrame(ALERT, str(uuid.uuid4()), 1, 1, 1, 9, 1700000000, 400, 250, 12000)
        frame2 = LoRaFrame(ALERT, str(uuid.uuid4()), 1, 1, 1, 9, 1700000000, 400, 250, 12000)
        p1 = encode(frame1, key)
        p2 = encode(frame2, key)

        self.assertEqual(len(p1), 46)
        self.assertEqual(decode(p1, key), frame1)
        # NFR03: el payload cifrado cambia por nonce único y no expone el texto claro.
        self.assertNotEqual(p1[20:38], p2[20:38])
        raw_tail = struct.pack("!hhH", 400, 250, 12000)
        self.assertNotIn(raw_tail, p1[20:38])

        # Manipular header o ciphertext debe fallar HMAC.
        for idx in (10, 25, 42):
            damaged = bytearray(p1)
            damaged[idx] ^= 1
            with self.assertRaisesRegex(ValueError, "HMAC"):
                decode(bytes(damaged), key)

    def test_receiver_stores_readings_and_alerts_deduplicates_sequence_and_logs_tamper(self) -> None:
        key = b"receiver-test-key"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            service = BrigadistService(
                "127.0.0.1",
                0,
                key,
                root / "alerts.json",
                db_path=root / "brigadist.db",
                radio_mode="udp",
            )
            try:
                reading = LoRaFrame(READING, str(uuid.uuid4()), 1, 1, 0, 1, 1700000000, 12, 250, 12100)
                alert = LoRaFrame(ALERT, str(uuid.uuid4()), 1, 1, 1, 2, 1700000005, 450, 250, 12050)
                dup_seq = LoRaFrame(READING, str(uuid.uuid4()), 1, 1, 0, 1, 1700000010, 15, 250, 12100)

                ack1 = service._receive(encode(reading, key), ("127.0.0.1", 50001))
                ack2 = service._receive(encode(alert, key), ("127.0.0.1", 50001))
                self.assertIsNotNone(ack1)
                self.assertIsNotNone(ack2)

                # Duplicado por mismo (node, sequence) no debe crear otro registro.
                service._receive(encode(dup_seq, key), ("127.0.0.1", 50001))

                # Paquete manipulado debe rechazarse y registrarse en security_errors.
                bad = bytearray(encode(alert, key))
                bad[24] ^= 0xFF
                self.assertIsNone(service._receive(bytes(bad), ("127.0.0.1", 50002)))

                st = service.status()
                self.assertEqual(st["readings_count"], 1)
                self.assertEqual(st["alerts_count"], 1)
                self.assertEqual(st["duplicate_frames"], 1)
                self.assertEqual(st["invalid_frames"], 1)
                self.assertEqual(service.readings_snapshot()[0]["zone"], "ZONE-F1")
                self.assertEqual(service.snapshot()[0]["event"], "VIBRATION_HIGH")
            finally:
                service.close()

    def test_proximity_classification_and_signal_trend(self) -> None:
        self.assertEqual(classify_proximity(-58.0, 8.0), ("MUY_CERCA", "Muy cerca", 1))
        self.assertEqual(classify_proximity(-76.0, 5.0), ("CERCA", "Cerca", 2))
        self.assertEqual(classify_proximity(-95.0, 2.0), ("MEDIO", "Media", 3))
        self.assertEqual(classify_proximity(-112.0, 1.0), ("LEJOS", "Lejos", 4))
        # SNR negativo fuerza banda LEJOS incluso con RSSI medio.
        self.assertEqual(classify_proximity(-80.0, -3.5), ("LEJOS", "Lejos", 4))

        smoothed, trend, _ = compute_signal_trend([-95.0, -94.0, -82.0])
        self.assertEqual(trend, "APPROACHING")
        self.assertAlmostEqual(smoothed, -90.3, places=1)

        _, trend_down, _ = compute_signal_trend([-70.0, -71.0, -85.0])
        self.assertEqual(trend_down, "RECEDING")

        _, trend_flat, _ = compute_signal_trend([-80.0, -79.5, -80.2])
        self.assertEqual(trend_flat, "STABLE")

    def test_radar_filters_emergency_nodes_orders_by_priority_and_updates_signal(self) -> None:
        key = b"radar-test-key"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            service = BrigadistService(
                "127.0.0.1",
                0,
                key,
                root / "alerts.json",
                db_path=root / "brigadist.db",
                radio_mode="udp",
            )
            try:
                # Nodo 1: alerta sin confirmar (lejos inicialmente).
                a1 = LoRaFrame(ALERT, str(uuid.uuid4()), 1, 2, 2, 1, 1700000001, 5200, 4000, 11900)
                # Nodo 2: alerta confirmada (cerca).
                a2 = LoRaFrame(ALERT, str(uuid.uuid4()), 2, 1, 1, 1, 1700000002, 420, 250, 12100)
                # Nodo 3: solo lectura periódica normal.
                r3 = LoRaFrame(READING, str(uuid.uuid4()), 3, 1, 0, 1, 1700000003, 10, 250, 12200)

                service._receive(encode(a1, key), ("127.0.0.1", 51001), rssi_dbm=-108.0, snr_db=1.0)
                service._receive(encode(a2, key), ("127.0.0.1", 51002), rssi_dbm=-72.0, snr_db=6.5)
                service._receive(encode(r3, key), ("127.0.0.1", 51003), rssi_dbm=-60.0, snr_db=9.0)
                self.assertTrue(service.acknowledge(a2.message_uid))

                # Por defecto solo muestra nodos en emergencia, ordenando WAITING antes de CONFIRMED.
                emerg = service.radar_nodes(only_emergency=True)
                self.assertEqual([n["node"] for n in emerg], [1, 2])
                self.assertEqual(emerg[0]["status"], "EMERGENCY_WAITING")
                self.assertEqual(emerg[0]["proximity_band"], "LEJOS")
                self.assertEqual(emerg[1]["status"], "EMERGENCY_CONFIRMED")
                self.assertEqual(emerg[1]["proximity_band"], "CERCA")

                # Con only_emergency=False incluye también el nodo normal.
                all_nodes = service.radar_nodes(only_emergency=False)
                self.assertEqual([n["node"] for n in all_nodes], [1, 2, 3])
                self.assertEqual(all_nodes[2]["status"], "NORMAL")

                # Búsqueda por texto (zona o evento).
                found = service.radar_nodes(only_emergency=True, query="hotspot")
                self.assertEqual([n["node"] for n in found], [1])

                # Simular que el brigadista se acerca al nodo 1 -> valor exacto (-62 dBm = MUY_CERCA)
                # y se refleja de inmediato en tendencia y gráfica RSSI.
                sig = service.set_simulated_signal(1, -62.0, 8.5)
                self.assertEqual(sig["trend"], "APPROACHING")
                self.assertEqual(sig["rssi_dbm"], -62.0)
                updated = service.radar_nodes(only_emergency=True, query="NODE-1")[0]
                self.assertEqual(updated["trend"], "APPROACHING")
                self.assertEqual(updated["proximity_band"], "MUY_CERCA")
                self.assertEqual(updated["rssi_dbm"], -62.0)
                rssi_chart = service.node_metrics(1)["rssi_series"]
                self.assertEqual(rssi_chart[-1]["rssi_dbm"], -62.0)
            finally:
                service.close()

    def test_node_metrics_groups_raw_points_by_sensor_and_metric(self) -> None:
        key = b"metrics-test-key"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            service = BrigadistService(
                "127.0.0.1",
                0,
                key,
                root / "alerts.json",
                db_path=root / "brigadist.db",
                radio_mode="udp",
            )
            try:
                # ADXL355: rms_g (metric=1, ALERT 0.42g) y frequency_hz (metric=5, READING 48.5Hz)
                f_rms = LoRaFrame(ALERT, str(uuid.uuid4()), 1, 1, 1, 1, 1700000001, 420, 250, 12000, metric=1)
                f_freq = LoRaFrame(READING, str(uuid.uuid4()), 1, 1, 0, 2, 1700000002, 485, 1000, 12000, metric=5)
                # AMG8833: maximum_c (metric=6, ALERT 46.5C) y hot_pixels (metric=8, ALERT 12px)
                f_tmax = LoRaFrame(ALERT, str(uuid.uuid4()), 1, 2, 2, 3, 1700000003, 4650, 4000, 11950, metric=6)
                f_px = LoRaFrame(ALERT, str(uuid.uuid4()), 1, 2, 2, 4, 1700000004, 12, 8, 11950, metric=8)

                for fr in (f_rms, f_freq, f_tmax, f_px):
                    pkt = encode(fr, key)
                    self.assertEqual(len(pkt), 46)
                    self.assertEqual(decode(pkt, key).metric, fr.metric)
                    service._receive(pkt, ("127.0.0.1", 52001), rssi_dbm=-78.0, snr_db=6.0)

                result = service.node_metrics(1)
                sensors_by_name = {s["sensor"]: s for s in result["sensors"]}
                self.assertIn("ADXL355", sensors_by_name)
                self.assertIn("AMG8833", sensors_by_name)

                adxl_metrics = {m["metric_key"]: m for m in sensors_by_name["ADXL355"]["metrics"]}
                self.assertAlmostEqual(adxl_metrics["rms_g"]["latest_value"], 0.42, places=2)
                self.assertEqual(adxl_metrics["rms_g"]["unit"], "g")
                self.assertTrue(adxl_metrics["rms_g"]["in_alert"])
                self.assertAlmostEqual(adxl_metrics["frequency_hz"]["latest_value"], 48.5, places=1)
                self.assertFalse(adxl_metrics["frequency_hz"]["in_alert"])

                amg_metrics = {m["metric_key"]: m for m in sensors_by_name["AMG8833"]["metrics"]}
                self.assertAlmostEqual(amg_metrics["maximum_c"]["latest_value"], 46.5, places=1)
                self.assertEqual(amg_metrics["hot_pixels"]["latest_value"], 12.0)
                self.assertEqual(len(result["rssi_series"]), 4)
            finally:
                service.close()

    def test_schematic_map_reconstructs_32x24_walls_and_zone_over_lora(self) -> None:
        key = b"map-test-key"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            service = BrigadistService(
                "127.0.0.1",
                0,
                key,
                root / "alerts.json",
                db_path=root / "brigadist.db",
                radio_mode="udp",
            )
            try:
                # 96 bytes = 32x24 bits con paredes en la primera fila (4 bytes 0xFF).
                bitmap = bytes([0xFF, 0xFF, 0xFF, 0xFF] + [0x00] * 92)
                meta_pkt = encode_map_meta(
                    message_uid=str(uuid.uuid4()),
                    node=1,
                    floor_id=2,
                    grid_cols=6,
                    grid_rows=4,
                    zone_x=1,
                    zone_y=1,
                    zone_w=2,
                    zone_h=2,
                    map_w=32,
                    map_h=24,
                    total_chunks=6,
                    key=key,
                )
                self.assertEqual(len(meta_pkt), 46)
                self.assertIsNotNone(service._receive(meta_pkt, ("127.0.0.1", 53001)))

                for idx in range(6):
                    chunk = bitmap[idx * MAP_CHUNK_DATA_BYTES : (idx + 1) * MAP_CHUNK_DATA_BYTES]
                    pkt = encode_map_chunk(
                        message_uid=str(uuid.uuid4()),
                        node=1,
                        chunk_index=idx,
                        data=chunk,
                        key=key,
                    )
                    self.assertEqual(len(pkt), 46)
                    self.assertIsNotNone(service._receive(pkt, ("127.0.0.1", 53001)))

                m = service.node_map(1)
                self.assertTrue(m["has_map"])
                self.assertTrue(m["complete"])
                self.assertEqual((m["map_w"], m["map_h"]), (32, 24))
                self.assertEqual((m["grid_cols"], m["grid_rows"]), (6, 4))
                self.assertEqual((m["zone_x"], m["zone_y"], m["zone_w"], m["zone_h"]), (1, 1, 2, 2))
                self.assertEqual(m["rows"][0], "1" * 32)
                self.assertEqual(m["rows"][1], "0" * 32)
            finally:
                service.close()

    def test_network_stats_filters_by_zone_and_time_window(self) -> None:
        key = b"stats-test-key"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            service = BrigadistService(
                "127.0.0.1",
                0,
                key,
                root / "alerts.json",
                db_path=root / "brigadist.db",
                radio_mode="udp",
            )
            try:
                a1 = LoRaFrame(ALERT, str(uuid.uuid4()), 1, 2, 2, 1, 1700000001, 4800, 4000, 12000, metric=6)
                r2 = LoRaFrame(READING, str(uuid.uuid4()), 2, 1, 0, 1, 1700000002, 50, 250, 12100, metric=1)
                service._receive(encode(a1, key), ("127.0.0.1", 54001), rssi_dbm=-70.0, snr_db=8.0)
                service._receive(encode(r2, key), ("127.0.0.1", 54002), rssi_dbm=-90.0, snr_db=4.0)

                all_stats = service.network_stats(minutes=60)
                self.assertEqual(all_stats["total_packets"], 2)
                self.assertEqual(all_stats["alerts_count"], 1)
                self.assertEqual(all_stats["readings_count"], 1)
                self.assertEqual(all_stats["unconfirmed_alerts"], 1)
                self.assertEqual(all_stats["avg_rssi_dbm"], -80.0)
                self.assertEqual(all_stats["avg_snr_db"], 6.0)
                self.assertEqual(all_stats["zones_available"], ["ZONE-F1", "ZONE-F2"])
                # ZONE-F1 en emergencia debe aparecer primero.
                self.assertEqual(all_stats["zones"][0]["zone"], "ZONE-F1")
                self.assertEqual(all_stats["zones"][0]["status"], "EMERGENCY_WAITING")

                # Filtrar solo por ZONE-F2.
                z2 = service.network_stats(zone="ZONE-F2", minutes=60)
                self.assertEqual(z2["total_packets"], 1)
                self.assertEqual(z2["alerts_count"], 0)
                self.assertEqual(len(z2["zones"]), 1)
                self.assertEqual(z2["zones"][0]["zone"], "ZONE-F2")
                self.assertEqual(z2["zones"][0]["status"], "NORMAL")
            finally:
                service.close()

    def test_receiver_memory_full_discards_oldest_normal_keeps_alerts_and_logs_warning(self) -> None:
        """US26 / SCRUM-98 Escenario 3: memoria llena descarta lectura normal más antigua, conserva alertas y loguea warning."""
        import logging

        key = b"memfull-test-key"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            service = BrigadistService(
                "127.0.0.1",
                0,
                key,
                root / "alerts.json",
                db_path=root / "brigadist.db",
                radio_mode="udp",
                max_packets=3,
            )
            try:
                r1_uid = str(uuid.uuid4())
                a1_uid = str(uuid.uuid4())
                r2_uid = str(uuid.uuid4())
                a2_uid = str(uuid.uuid4())

                r1 = LoRaFrame(READING, r1_uid, 1, 1, 0, 1, 1700000001, 10, 250, 12100)
                a1 = LoRaFrame(ALERT, a1_uid, 1, 1, 1, 2, 1700000002, 420, 250, 12000)
                r2 = LoRaFrame(READING, r2_uid, 1, 1, 0, 3, 1700000003, 12, 250, 12100)
                a2 = LoRaFrame(ALERT, a2_uid, 2, 2, 2, 4, 1700000004, 5100, 4000, 11900)

                service._receive(encode(r1, key), ("127.0.0.1", 55001))
                service._receive(encode(a1, key), ("127.0.0.1", 55001))
                service._receive(encode(r2, key), ("127.0.0.1", 55001))

                # Memoria llena (3/3): al llegar una alerta válida debe descartar r1 (normal más antigua) y registrar warning.
                with self.assertLogs("app.datos.repositorios.sqlite_repo", level=logging.WARNING) as cm:
                    ack = service._receive(encode(a2, key), ("127.0.0.1", 55002))

                self.assertIsNotNone(ack)
                self.assertTrue(any("memory full" in msg.lower() for msg in cm.output))

                reading_uids = {r["message_uid"] for r in service.readings_snapshot()}
                alert_uids = {a["message_uid"] for a in service.snapshot()}
                self.assertNotIn(r1_uid, reading_uids)
                self.assertIn(r2_uid, reading_uids)
                self.assertEqual(alert_uids, {a1_uid, a2_uid})

                st = service.status()
                self.assertEqual(st["alerts_count"], 2)
                self.assertEqual(st["readings_count"], 1)
                self.assertEqual(st["evicted_readings"], 1)
                self.assertEqual(st["storage_warnings"], 1)
            finally:
                service.close()

    def test_nfr02_latency_and_concurrent_multi_node_throughput(self) -> None:
        """NFR02 / SCRUM-100: latencia acotada para lecturas/alertas y throughput concurrente sin pérdida."""
        import concurrent.futures
        import time

        key = b"nfr02-test-key"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            service = BrigadistService(
                "127.0.0.1",
                0,
                key,
                root / "alerts.json",
                db_path=root / "brigadist.db",
                radio_mode="udp",
                max_packets=500,
            )
            try:
                # 1) Latencia individual de lectura periódica (< 500 ms) y alerta (< 250 ms).
                r_pkt = encode(LoRaFrame(READING, str(uuid.uuid4()), 1, 1, 0, 1, 1700000100, 20, 250, 12100), key)
                t0 = time.perf_counter()
                ack_r = service._receive(r_pkt, ("127.0.0.1", 56001))
                reading_ms = (time.perf_counter() - t0) * 1000
                self.assertIsNotNone(ack_r)
                self.assertLess(reading_ms, 500.0)

                a_pkt = encode(LoRaFrame(ALERT, str(uuid.uuid4()), 1, 1, 1, 2, 1700000101, 450, 250, 11900), key)
                t1 = time.perf_counter()
                ack_a = service._receive(a_pkt, ("127.0.0.1", 56001))
                alert_ms = (time.perf_counter() - t1) * 1000
                self.assertIsNotNone(ack_a)
                self.assertLess(alert_ms, 250.0)

                # 2) Throughput concurrente: 5 nodos enviando 10 paquetes cada uno (50 paquetes) sin pérdida.
                packets: list[tuple[bytes, tuple[str, int]]] = []
                for node_id in range(2, 7):
                    for seq in range(1, 11):
                        ftype = ALERT if seq % 5 == 0 else READING
                        evt = 1 if ftype == ALERT else 0
                        pkt = encode(
                            LoRaFrame(ftype, str(uuid.uuid4()), node_id, 1, evt, seq, 1700000200 + seq, 300, 250, 12000),
                            key,
                        )
                        packets.append((pkt, ("127.0.0.1", 56100 + node_id)))

                start = time.perf_counter()
                with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
                    futures = [pool.submit(service._receive, pkt, src) for pkt, src in packets]
                    acks = [f.result() for f in futures]
                elapsed_s = max(time.perf_counter() - start, 1e-6)
                throughput_pps = len(packets) / elapsed_s

                self.assertTrue(all(a is not None for a in acks))
                st = service.status()
                # 50 concurrentes + 2 iniciales = 52 paquetes sin pérdida ni errores.
                self.assertEqual(st["alerts_count"] + st["readings_count"], 52)
                self.assertEqual(st["invalid_frames"], 0)
                self.assertEqual(st["duplicate_frames"], 0)
                self.assertGreaterEqual(throughput_pps, 20.0)
            finally:
                service.close()

    def test_scrum_103_104_stats_active_nodes_empty_zone_and_date_range_validation(self) -> None:
        """US27/US28 (SCRUM-103/104): active_nodes, última lectura por nodo, zona vacía y validación from > to."""
        key = b"us2728-test-key"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            service = BrigadistService(
                "127.0.0.1",
                0,
                key,
                root / "alerts.json",
                db_path=root / "brigadist.db",
                radio_mode="udp",
            )
            try:
                r1 = LoRaFrame(READING, str(uuid.uuid4()), 1, 1, 0, 1, 1700000001, 250, 500, 12100, metric=1)
                service._receive(encode(r1, key), ("127.0.0.1", 57001))

                stats = service.network_stats()
                self.assertEqual(stats["active_nodes"], 1)
                self.assertIsNotNone(stats["zones"][0]["nodes"][0]["last_value"])
                self.assertIsNone(stats["empty_zone_message"])

                # Zona sin nodos registrados devuelve "No nodes in this zone".
                empty = service.network_stats(zone="ZONE-EMPTY")
                self.assertEqual(empty["active_nodes"], 0)
                self.assertEqual(empty["empty_zone_message"], "No nodes in this zone")

                # Rango de fechas inválido (to < from) lanza ValueError.
                with self.assertRaises(ValueError):
                    service.network_stats(
                        from_ts="2026-12-07T12:00:00+00:00",
                        to_ts="2026-12-07T10:00:00+00:00",
                    )
            finally:
                service.close()


if __name__ == "__main__":
    unittest.main()
