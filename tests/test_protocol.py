"""Offline protocol tests; never connect to a real charging station."""
import asyncio
import base64
import hashlib
import importlib.util
from pathlib import Path
import struct
import unittest

MODULE = Path(__file__).parents[1]/"custom_components/electros_local_monitor/local.py"
spec = importlib.util.spec_from_file_location("electros_protocol", MODULE)
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)


def telemetry(status=2, amps=10, current=102):
    fields = ["private-placeholder"]*33
    for i, value in {7: amps, 8: status, 9: current, 10: 222, 11: 4995889, 12: 22644}.items():
        fields[i] = str(value)
    return "\n".join(fields).encode()


def server_frame(payload, opcode=1, fin=True):
    first = (128 if fin else 0) | opcode
    if len(payload) < 126:
        return bytes([first, len(payload)]) + payload
    return bytes([first, 126]) + struct.pack("!H", len(payload)) + payload


async def client_frame(reader):
    first, second = await reader.readexactly(2)
    assert second & 128
    length = second & 127
    mask = await reader.readexactly(4)
    payload = await reader.readexactly(length)
    return first & 15, bytes(v ^ mask[i % 4] for i, v in enumerate(payload))


class ParserTests(unittest.TestCase):
    def test_local_scales(self):
        data = api.parse_telemetry(telemetry().decode())
        self.assertEqual(data["power"], 2264.4)
        self.assertEqual(data["voltage"], 222)
        self.assertEqual(data["energy"], 4.995889)
        self.assertEqual(data["current"], 10.2)

    def test_offline_codes_and_overcurrent(self):
        for code in (7, 77):
            data = api.parse_telemetry(telemetry(status=code).decode())
            self.assertEqual(data["status"], "offline")
            self.assertFalse(data["online"])
        data = api.parse_telemetry(telemetry(status=32).decode())
        self.assertEqual(data["status"], "overcurrent")
        self.assertTrue(data["online"])

    def test_bad_numeric_data(self):
        for text in ["", telemetry().decode().replace("22644", "nan"),
                     telemetry().decode().replace("222", "-1"),
                     telemetry().decode().replace("\n2\n", "\n2.5\n")]:
            with self.subTest(text=text[:10]), self.assertRaises(ValueError):
                api.parse_telemetry(text)

    def test_current_encoding(self):
        for amps in api.SUPPORTED_AMPS:
            self.assertEqual(api.command_payload("start", amps, 32), f"start\n{(32-amps)//2}\n0\n".encode())
        self.assertEqual(api.command_payload("stop", None, 6), b"stop")

    def test_command_allowlist_and_limits(self):
        for action, amps, limit in [("settings", 6, 16), ("resetkwt", None, 6),
                                    ("start", 7, 16), ("start", 32, 16),
                                    ("start", 6.0, 16), ("start", 6, 7)]:
            with self.subTest(action=action, amps=amps), self.assertRaises(ValueError):
                api.command_payload(action, amps, limit)

    def test_remote_target_rejected(self):
        for host in ["8.8.8.8", "example.com", "::1", "192.168.1.1\r\nstop"]:
            with self.assertRaises(ValueError):
                api.ElectroSClient(host)


class WireTests(unittest.IsolatedAsyncioTestCase):
    async def start_station(self, after_handshake):
        self.received = []
        self.server_errors = []
        self.tasks = set()

        async def handler(reader, writer):
            self.tasks.add(asyncio.current_task())
            try:
                header = (await reader.readuntil(b"\r\n\r\n")).decode()
                key = next(line.split(":", 1)[1].strip() for line in header.split("\r\n") if line.startswith("Sec-WebSocket-Key:"))
                accept = base64.b64encode(hashlib.sha1((key+"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
                writer.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: "+accept+"\r\n\r\n").encode())
                await writer.drain()
                await after_handshake(reader, writer)
            except (ConnectionError, asyncio.IncompleteReadError):
                pass
            except Exception as error:
                self.server_errors.append(error)
            finally:
                writer.close()
                await writer.wait_closed()

        self.server = await asyncio.start_server(handler, "127.0.0.1", 0)
        return self.server.sockets[0].getsockname()[1]

    async def asyncTearDown(self):
        if hasattr(self, "server"):
            self.server.close()
            await self.server.wait_closed()
            for task in self.tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*self.tasks, return_exceptions=True)
            self.assertEqual(self.server_errors, [])

    async def test_read_fragmented_with_ping_and_only_ack(self):
        async def station(reader, writer):
            writer.write(server_frame(b"ping", 9))
            writer.write(server_frame(telemetry()[:40], fin=False))
            writer.write(server_frame(telemetry()[40:], opcode=0))
            await writer.drain()
            self.received.append(await client_frame(reader))
            self.received.append(await client_frame(reader))
        port = await self.start_station(station)
        data = await api.ElectroSClient("127.0.0.1", port=port).read()
        await asyncio.sleep(0)
        self.assertEqual(data["status"], "charging")
        self.assertEqual(self.received, [(10, b"ping"), (1, b"OK")])

    async def test_controls_disabled_before_any_connection(self):
        client = api.ElectroSClient("127.0.0.1", port=1)
        for action in ["start", "stop"]:
            with self.assertRaises(PermissionError):
                await client.command(action, 6)

    async def test_start_confirmation(self):
        async def station(reader, writer):
            writer.write(server_frame(telemetry(status=1, current=0)))
            await writer.drain()
            self.received.append(await client_frame(reader))
            self.received.append(await client_frame(reader))
            writer.write(server_frame(telemetry(amps=12)))
            await writer.drain()
            await client_frame(reader)
        port = await self.start_station(station)
        data = await api.ElectroSClient("127.0.0.1", port=port, controls=True, max_amps=16).command("start", 12)
        self.assertEqual(data["configured_current"], 12)
        self.assertEqual(self.received, [(1, b"OK"), (1, b"start\n10\n0\n")])

    async def test_stop_confirmation(self):
        async def station(reader, writer):
            writer.write(server_frame(telemetry()))
            await writer.drain()
            self.received.append(await client_frame(reader))
            self.received.append(await client_frame(reader))
            writer.write(server_frame(telemetry(status=4, current=0)))
            await writer.drain()
            await client_frame(reader)
        port = await self.start_station(station)
        data = await api.ElectroSClient("127.0.0.1", port=port, controls=True).command("stop")
        self.assertEqual(data["status"], "blocked")
        self.assertEqual(self.received[-1], (1, b"stop"))

    async def test_lost_response_does_not_retry(self):
        async def station(reader, writer):
            writer.write(server_frame(telemetry()))
            await writer.drain()
            self.received.append(await client_frame(reader))
            self.received.append(await client_frame(reader))
            # Disconnect AFTER receiving the command, before confirming it.
        port = await self.start_station(station)
        with self.assertRaises(api.CommandUnconfirmed):
            await api.ElectroSClient("127.0.0.1", port=port, controls=True).command("start", 6)
        self.assertEqual(self.received.count((1, b"start\n13\n0\n")), 1)

    async def test_start_rejected_on_fault(self):
        async def station(reader, writer):
            writer.write(server_frame(telemetry(status=16)))
            await writer.drain()
            self.received.append(await client_frame(reader))
        port = await self.start_station(station)
        with self.assertRaises(ValueError):
            await api.ElectroSClient("127.0.0.1", port=port, controls=True).command("start", 6)
        self.assertNotIn((1, b"start\n13\n0\n"), self.received)


if __name__ == "__main__":
    unittest.main()
