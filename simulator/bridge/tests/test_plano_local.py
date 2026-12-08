"""Pruebas unitarias del plano local del bridge y su zona en grilla (SQLite)."""

from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

from app.datos.canales.consulta_client import ConsultaError
from app.datos.db import Database
from app.datos.repositorios.plano_repo import PlanoRepo
from app.datos.repositorios.registro_repo import RegistroRepo
from app.negocio.plano import MAX_JPG_BYTES, ServicioPlano, jpeg_dimensions


def _fake_jpeg(width: int = 1280, height: int = 720) -> bytes:
    """Construye un JPEG mínimo válido con SOI + SOF0 + EOI para pruebas."""
    sof0_payload = struct.pack("!BHHB", 8, height, width, 3) + b"\x01\x11\x00\x02\x11\x00\x03\x11\x00"
    sof0 = b"\xff\xc0" + struct.pack("!H", len(sof0_payload) + 2) + sof0_payload
    return b"\xff\xd8\xff\xe0\x00\x04\x00\x00" + sof0 + b"\xff\xd9"


class PlanoLocalTest(unittest.TestCase):
    def test_jpeg_dimensions_extracts_width_and_height(self) -> None:
        self.assertEqual(jpeg_dimensions(_fake_jpeg(1920, 1080)), (1920, 1080))
        self.assertEqual(jpeg_dimensions(b"not-a-jpeg"), (None, None))

    def test_save_image_zone_replace_and_delete_in_sqlite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "bridge_local.db")
            svc = ServicioPlano(PlanoRepo(db), "NODE-FLOOR-1")
            try:
                self.assertFalse(svc.metadata()["has_plan"])

                # Rechaza archivo que no es JPEG y archivo > 5 MB.
                with self.assertRaises(ValueError):
                    svc.guardar_imagen(b"PNG...", "plano.png")
                with self.assertRaises(ValueError):
                    svc.guardar_imagen(b"\xff\xd8\xff" + b"\x00" * MAX_JPG_BYTES, "grande.jpg")

                # Guarda JPEG válido y extrae dimensiones.
                img1 = _fake_jpeg(1280, 720)
                meta = svc.guardar_imagen(img1, "piso1.jpg")
                self.assertTrue(meta["has_plan"])
                self.assertEqual(meta["filename"], "piso1.jpg")
                self.assertEqual((meta["width"], meta["height"]), (1280, 720))
                stored = svc.imagen()
                self.assertIsNotNone(stored)
                self.assertEqual(stored[0], img1)

                # Guarda coordenadas de zona en grilla.
                zmeta = svc.guardar_zona(
                    grid_cols=8, grid_rows=5, zone_x=2, zone_y=1, zone_w=3, zone_h=2
                )
                self.assertEqual((zmeta["grid_cols"], zmeta["grid_rows"]), (8, 5))
                self.assertEqual((zmeta["zone_x"], zmeta["zone_y"], zmeta["zone_w"], zmeta["zone_h"]), (2, 1, 3, 2))

                # Reemplazar imagen conserva la zona previamente configurada.
                img2 = _fake_jpeg(1600, 900)
                meta2 = svc.guardar_imagen(img2, "piso1_v2.jpg")
                self.assertEqual((meta2["width"], meta2["height"]), (1600, 900))
                self.assertEqual((meta2["grid_cols"], meta2["zone_x"]), (8, 2))

                # Eliminar limpia el registro.
                self.assertTrue(svc.eliminar())
                self.assertFalse(svc.metadata()["has_plan"])
                self.assertIsNone(svc.imagen())
            finally:
                db.close()

    def test_sync_upload_on_registration_and_download_from_consulta(self) -> None:
        class _FakeConsulta:
            configurado = True

            def __init__(self) -> None:
                self.uploaded: list[tuple[int, bytes, str, str]] = []
                self.remote_img: bytes | None = None
                self.fail_upload: str | None = None

            def obtener_zona(self, zone_id: int, _token: str) -> dict:
                return {"zone_id": zone_id, "floor_id": 7}

            def subir_plano_piso(self, floor_id: int, data: bytes, filename: str, token: str) -> dict:
                if self.fail_upload:
                    raise ConsultaError(400, self.fail_upload)
                self.uploaded.append((floor_id, data, filename, token))
                self.remote_img = data
                return {"floor_id": floor_id}

            def descargar_plano_piso(self, _floor_id: int, _token: str) -> bytes | None:
                return self.remote_img

        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "bridge_local.db")
            reg_repo = RegistroRepo(db)
            consulta = _FakeConsulta()
            svc = ServicioPlano(PlanoRepo(db), "NODE-FLOOR-1", consulta=consulta, registro_repo=reg_repo)
            try:
                # 1) Plano primero, antes de registrar -> queda local sin sincronizar.
                img = _fake_jpeg(1280, 720)
                m = svc.guardar_imagen(img, "piso1.jpg")
                self.assertFalse(m["synced"])

                # 2) Al registrar con zone_id=3, sincroniza automáticamente al floor_id=7.
                synced = svc.sincronizar_subida("fb-token", zone_id=3)
                self.assertTrue(synced["synced"])
                self.assertEqual(synced["floor_id"], 7)
                self.assertIsNone(synced["sync_error"])
                self.assertEqual(len(consulta.uploaded), 1)
                self.assertEqual(consulta.uploaded[0][0], 7)

                # 3) Si falla la subida (p. ej. imagen no HD), conserva el plano local y guarda sync_error.
                consulta.fail_upload = "Resolución mínima 1280x720"
                svc.guardar_imagen(_fake_jpeg(640, 480), "chico.jpg")
                failed = svc.sincronizar_subida("fb-token", zone_id=3)
                self.assertTrue(failed["has_plan"])
                self.assertFalse(failed["synced"])
                self.assertIn("1280x720", failed["sync_error"])

                # 4) Si se elimina local y el nodo está registrado, sincronizar() descarga desde consulta.
                consulta.fail_upload = None
                svc.eliminar()
                reg_repo.guardar_solicitud(
                    codigo="NODE-FLOOR-1", registration_id="r1", poll_secret="s1",
                    nombre="Piso 1", building_id=1, zone_id=3, expires_at=None,
                )
                pulled = svc.sincronizar("fb-token")
                self.assertTrue(pulled["has_plan"])
                self.assertTrue(pulled["synced"])
                self.assertEqual(pulled["floor_id"], 7)
                self.assertEqual(svc.imagen()[0], img)
                # Verifica que se generó la matriz esquemática 32x24 = 96 bytes en BD local.
                esq = svc.esquema_lora()
                self.assertIsNotNone(esq)
                self.assertEqual((esq["map_w"], esq["map_h"]), (32, 24))
                self.assertEqual(len(esq["bitmap_bytes"]), 96)
            finally:
                db.close()

    def test_bidirectional_map_cells_and_delete_sync(self) -> None:
        img = _fake_jpeg(1920, 1080)

        class _FullFakeConsulta:
            configurado = True

            def __init__(self) -> None:
                self.floorplan_url: str | None = "/floors/1/floorplan"
                self.remote_img: bytes | None = img
                self.grid_rows = 16
                self.grid_cols = 20
                self.zones = [
                    {
                        "zone_id": 1,
                        "name": "Zona piso 1",
                        "grid_cells": [{"row": 2, "col": 2}, {"row": 2, "col": 3}],
                    },
                    {
                        "zone_id": 9,
                        "name": "Zona vecina",
                        "grid_cells": [{"row": 0, "col": 0}],
                    },
                ]
                self.deleted = False

            def obtener_zona(self, zone_id: int, _token: str) -> dict:
                return {"zone_id": zone_id, "floor_id": 1, "name": "Zona piso 1"}

            def obtener_mapa_piso(self, floor_id: int, _token: str) -> dict:
                return {
                    "floor": {
                        "floor_id": floor_id,
                        "name": "Piso 1",
                        "grid_rows": self.grid_rows,
                        "grid_cols": self.grid_cols,
                        "floorplan_url": self.floorplan_url,
                    },
                    "zones": self.zones,
                }

            def descargar_plano_piso(self, _floor_id: int, _token: str) -> bytes | None:
                return self.remote_img

            def actualizar_celdas_zona(self, zone_id: int, cells: list[dict[str, int]], _token: str) -> dict:
                for z in self.zones:
                    if z["zone_id"] == zone_id:
                        z["grid_cells"] = cells
                        return z
                raise AssertionError("zone not found")

            def limpiar_celdas_zona(self, zone_id: int, _token: str) -> None:
                for z in self.zones:
                    if z["zone_id"] == zone_id:
                        z["grid_cells"] = []

            def eliminar_plano_piso(self, _floor_id: int, _token: str) -> None:
                self.deleted = True
                self.floorplan_url = None
                self.remote_img = None

        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "bridge_local.db")
            reg_repo = RegistroRepo(db)
            reg_repo.guardar_solicitud(
                codigo="NODE-FLOOR-1", registration_id="r1", poll_secret="s1",
                nombre="Piso 1", building_id=1, zone_id=1, expires_at=None,
            )
            consulta = _FullFakeConsulta()
            svc = ServicioPlano(PlanoRepo(db), "NODE-FLOOR-1", consulta=consulta, registro_repo=reg_repo)
            try:
                # 1) Pull trae imagen, grilla 16x20, celdas propias y otras zonas.
                pulled = svc.sincronizar("fb-token")
                self.assertTrue(pulled["has_plan"])
                self.assertEqual((pulled["grid_cols"], pulled["grid_rows"]), (20, 16))
                self.assertEqual(pulled["grid_cells"], [{"row": 2, "col": 2}, {"row": 2, "col": 3}])
                self.assertEqual(len(pulled["other_zones"]), 1)
                self.assertEqual(pulled["other_zones"][0]["name"], "Zona vecina")
                self.assertEqual((pulled["zone_x"], pulled["zone_y"], pulled["zone_w"], pulled["zone_h"]), (2, 2, 2, 1))

                # 2) Editar celdas desde el bridge sincroniza inmediatamente hacia consulta y SQLite.
                updated = svc.guardar_celdas(
                    [{"row": 4, "col": 5}, {"row": 5, "col": 6}],
                    bearer_token="fb-token",
                )
                self.assertEqual(consulta.zones[0]["grid_cells"], [{"row": 4, "col": 5}, {"row": 5, "col": 6}])
                self.assertEqual(updated["grid_cells"], [{"row": 4, "col": 5}, {"row": 5, "col": 6}])
                self.assertEqual((updated["zone_x"], updated["zone_y"], updated["zone_w"], updated["zone_h"]), (5, 4, 2, 2))

                # 3) Eliminar desde el bridge elimina también en consulta.
                self.assertTrue(svc.eliminar_sincronizado(bearer_token="fb-token"))
                self.assertTrue(consulta.deleted)
                self.assertFalse(svc.metadata()["has_plan"])
            finally:
                db.close()


if __name__ == "__main__":
    unittest.main()
