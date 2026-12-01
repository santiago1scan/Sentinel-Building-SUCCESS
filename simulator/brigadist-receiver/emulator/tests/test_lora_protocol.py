import struct
import tempfile
import unittest
import uuid
from pathlib import Path

from app.core.lora_protocol import ALERT, READING, LoRaFrame, decode, encode
from app.negocio.brigadist_service import BrigadistService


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


if __name__ == "__main__":
    unittest.main()
