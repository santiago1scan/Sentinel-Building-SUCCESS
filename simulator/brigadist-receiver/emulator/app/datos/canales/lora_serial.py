"""Adaptador USB-Serial para el Heltec WiFi LoRa 32 V3.2 actuando como módem RF.

Se selecciona con BRIGADIST_RADIO_MODE=serial; usa la misma interfaz de callback
que `LoRaReceiverChannel` (UDP), aislando la capa de negocio del hardware.
"""

from __future__ import annotations

import threading
from collections.abc import Callable

from app.core.lora_protocol import TOTAL_FRAME_BYTES


class LoRaSerialChannel:
    """Lee tramas binarias fijas de 46 bytes desde un puerto serie USB del Heltec."""

    def __init__(
        self,
        device: str,
        baudrate: int,
        on_packet: Callable[[bytes, tuple[str, int]], bytes | None],
    ) -> None:
        try:
            import serial  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "pyserial es requerido para BRIGADIST_RADIO_MODE=serial"
            ) from exc

        self.device = device
        self.baudrate = baudrate
        self.on_packet = on_packet
        self._serial = serial.Serial(device, baudrate=baudrate, timeout=0.5)
        self._running = True
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._listen, name="lora-serial", daemon=True)
        self._thread.start()

    def _listen(self) -> None:
        while self._running:
            try:
                packet = self._serial.read(TOTAL_FRAME_BYTES)
                if len(packet) != TOTAL_FRAME_BYTES:
                    continue
                response = self.on_packet(packet, (self.device, 0))
                if response:
                    self.send(response, (self.device, 0))
            except OSError:
                if self._running:
                    continue

    def send(self, packet: bytes, _destination: tuple[str, int]) -> None:
        with self._lock:
            self._serial.write(packet)
            self._serial.flush()

    def close(self) -> None:
        self._running = False
        try:
            self._serial.close()
        except OSError:
            pass
