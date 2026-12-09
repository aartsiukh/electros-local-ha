"""Bounded local WebSocket client; never logs complete station messages."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import ipaddress
import math
import os
import struct

SUPPORTED_AMPS = tuple(range(6, 33, 2))
STATUS = {0: "waiting", 1: "connected", 2: "charging", 3: "charging_fault",
          4: "blocked", 5: "low_voltage", 6: "communication_fault", 7: "offline",
          16: "leakage_fault", 32: "overcurrent", 64: "diode_fault", 77: "offline"}


class CommandUnconfirmed(Exception):
    """Command may have reached the station; do not retry automatically."""


def parse_telemetry(payload: str) -> dict:
    fields = payload.split("\n")
    if len(fields) < 13:
        raise ValueError("Incomplete ElectroS telemetry")

    def number(index, lower, upper):
        try:
            value = float(fields[index])
        except (ValueError, IndexError):
            raise ValueError("Invalid numeric telemetry") from None
        if not math.isfinite(value) or not lower <= value <= upper:
            raise ValueError("Telemetry outside supported range")
        return value

    code = number(8, 0, 65535)
    configured = number(7, 0, 100)
    if not code.is_integer() or not configured.is_integer():
        raise ValueError("Invalid discrete telemetry")
    return {"online": int(code) not in (7, 77), "status_code": int(code), "status": STATUS.get(int(code), "unknown"),
            "configured_current": int(configured), "current": number(9, 0, 1000)/10,
            "voltage": number(10, 0, 500), "energy": number(11, 0, 1e15)/1e6,
            "power": number(12, 0, 1e7)/10}


def command_payload(action: str, amps: int | None, max_amps: int) -> bytes:
    if max_amps not in SUPPORTED_AMPS:
        raise ValueError("Unsupported configured current limit")
    if action == "stop":
        return b"stop"
    if action != "start" or type(amps) is not int or amps not in SUPPORTED_AMPS or amps > max_amps:
        raise ValueError("Invalid action or current above configured limit")
    # Firmware uses selectedIndex, NOT the HTML option's value or amperes.
    index = (32 - amps)//2
    return f"start\n{index}\n0\n".encode()


def frame(opcode: int, payload: bytes = b"") -> bytes:
    if opcode not in (1, 8, 10) or len(payload) > 125:
        raise ValueError("Unsupported outbound frame")
    mask = os.urandom(4)
    return bytes([0x80 | opcode, 0x80 | len(payload)]) + mask + bytes(v ^ mask[i % 4] for i, v in enumerate(payload))


class ElectroSClient:
    def __init__(self, host: str, *, controls=False, max_amps=6, port=80, timeout=8):
        address = ipaddress.ip_address(host)
        if address.version != 4 or not address.is_private:
            raise ValueError("Local IPv4 address required")
        if max_amps not in SUPPORTED_AMPS:
            raise ValueError("Invalid current limit")
        self.host, self.port, self.timeout = str(address), port, timeout
        self.controls, self.max_amps = controls, max_amps

    async def read(self):
        return await self._exchange(None, None)

    async def command(self, action: str, amps=None):
        if not self.controls:
            raise PermissionError("Charging controls are disabled")
        payload = command_payload(action, amps, self.max_amps)
        return await self._exchange(payload, (action, amps))

    async def _message(self, reader, writer):
        chunks = bytearray()
        started = False
        for _ in range(32):
            first, second = await reader.readexactly(2)
            if first & 0x70 or second & 0x80:
                raise ValueError("Unsupported server frame")
            opcode, length = first & 15, second & 127
            if length == 126:
                length = struct.unpack("!H", await reader.readexactly(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", await reader.readexactly(8))[0]
            if length > 65536 or len(chunks) + length > 65536:
                raise ValueError("Telemetry too large")
            if opcode >= 8 and (length > 125 or not first & 0x80):
                raise ValueError("Invalid control frame")
            data = await reader.readexactly(length)
            if opcode == 9:
                writer.write(frame(10, data))
                await writer.drain()
                continue
            if opcode == 10:
                continue
            if opcode == 8:
                raise ConnectionError("Station closed connection")
            if opcode == 1 and not started:
                started = True
            elif opcode != 0 or not started:
                raise ValueError("Unexpected WebSocket message")
            chunks.extend(data)
            if first & 0x80:
                return parse_telemetry(chunks.decode("utf-8"))
        raise ValueError("No complete telemetry message")

    async def _exchange(self, payload, desired):
        writer = None
        sent = False
        try:
            async with asyncio.timeout(self.timeout):
                reader, writer = await asyncio.open_connection(self.host, self.port, limit=65536)
                key = base64.b64encode(os.urandom(16)).decode()
                writer.write((f"GET /ws HTTP/1.1\r\nHost: {self.host}:{self.port}\r\nUpgrade: websocket\r\n"
                              f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
                await writer.drain()
                header = await reader.readuntil(b"\r\n\r\n")
                lines = header.decode("ascii").split("\r\n")
                headers = dict(line.split(":", 1) for line in lines[1:] if ":" in line)
                headers = {k.lower(): v.strip() for k, v in headers.items()}
                expected = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
                if " 101 " not in lines[0] or headers.get("sec-websocket-accept") != expected:
                    raise ValueError("Invalid WebSocket handshake")
                state = await self._message(reader, writer)
                writer.write(frame(1, b"OK"))
                await writer.drain()
                if payload is None:
                    return state
                if desired[0] == "start" and state["status_code"] not in (0, 1, 2, 4):
                    raise ValueError("Station fault or unknown state; start rejected")
                writer.write(frame(1, payload))
                sent = True
                await writer.drain()
                for _ in range(16):
                    state = await self._message(reader, writer)
                    writer.write(frame(1, b"OK"))
                    await writer.drain()
                    if desired[0] == "start":
                        confirmed = state["status_code"] == 2 and state["configured_current"] == desired[1]
                    else:
                        confirmed = state["status_code"] in (0, 1, 4) and state["current"] < 0.5
                    if confirmed:
                        return state
                raise CommandUnconfirmed("Command sent but not confirmed; check the station")
        except (OSError, TimeoutError, EOFError, ValueError, UnicodeError) as error:
            if sent:
                raise CommandUnconfirmed("Command may have reached the station; check its actual state before retrying") from error
            raise
        finally:
            if writer is not None:
                writer.close()
                try:
                    await asyncio.wait_for(writer.wait_closed(), 1)
                except (OSError, TimeoutError):
                    pass
