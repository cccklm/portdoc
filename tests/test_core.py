import ctypes
import struct
import unittest
from ctypes import wintypes
from unittest.mock import patch

from portdoc.forwarding import parse_docker_ports, parse_portproxy
from portdoc.render import display_width, render
from portdoc.models import Forwarding, Listener, Report
from portdoc.windows import decode_ipv4, decode_listeners, decode_port, get_process_image_path


class TableDecodingTests(unittest.TestCase):
    def test_network_byte_order_ports(self):
        self.assertEqual(decode_port(0), 0)
        self.assertEqual(decode_port(0x00000050), 80)
        self.assertEqual(decode_port(0xBBBBFFFF), 65535)

    def test_ipv4_address(self):
        self.assertEqual(decode_ipv4(struct.unpack("<I", b"\x01\x00\xa8\xc0")[0]), "192.168.0.1")

    def test_tcp4_listener_table(self):
        buffer = ctypes.create_string_buffer(4 + 2 * 24 + 8)
        struct.pack_into("<I", buffer, 0, 2)
        struct.pack_into("<IIIIII", buffer, 4, 3, 0, 80, 0, 0, 123)
        struct.pack_into("<IIIIII", buffer, 28, 3, struct.unpack("<I", b"\x01\x00\xa8\xc0")[0], 0x000001BB, 0, 0, 456)
        items = decode_listeners(buffer, "tcp", 2)
        self.assertEqual([(item.address, item.port, item.pid) for item in items], [("0.0.0.0", 80, 123), ("192.168.0.1", 443, 456)])

    def test_tcp6_listener_table(self):
        buffer = ctypes.create_string_buffer(4 + 56 + 8)
        struct.pack_into("<I", buffer, 0, 1)
        buffer[4:20] = bytes.fromhex("00000000000000000000000000000001")
        struct.pack_into("<I", buffer, 20, 0)
        struct.pack_into("<I", buffer, 24, 80)
        struct.pack_into("<I", buffer, 56, 42)
        item = decode_listeners(buffer, "tcp", 23)[0]
        self.assertEqual((item.address, item.port, item.pid), ("::1", 80, 42))

    def test_real_process_lookup(self):
        import os

        name, path, error = get_process_image_path(os.getpid())
        self.assertIsNone(error)
        self.assertEqual(name.lower(), "python.exe")
        self.assertTrue(path and path.lower().endswith("python.exe"))


class ForwardingParserTests(unittest.TestCase):
    def test_portproxy_parses_header_and_rows(self):
        output = """
Listen Address        Port        Connect Address        Port
-------------------   ---------   --------------------   ---------
0.0.0.0               8080         192.168.1.5            80
[::]                  9000         [::1]                  9001
invalid               99999        1.2.3.4                 10
"""
        items = parse_portproxy(output, "v4tov4")
        self.assertEqual([(item.listen_address, item.listen_port, item.connect_address, item.connect_port) for item in items], [("0.0.0.0", 8080, "192.168.1.5", 80), ("[::]", 9000, "[::1]", 9001)])

    def test_docker_ports(self):
        output = '{"ID":"abc123","Names":"web","Ports":"0.0.0.0:8080->80/tcp, [::]:8443->443/tcp, 80/tcp"}\n'
        items = parse_docker_ports(output)
        self.assertEqual([(item.host_address, item.host_port, item.container_port) for item in items], [("0.0.0.0", 8080, 80), ("::", 8443, 443)])


class RenderTests(unittest.TestCase):
    def test_width_and_chinese_rendering(self):
        self.assertEqual(display_width("端口"), 4)
        report = Report("2026-12-01T10:00:00+08:00", "PC", "0.1.0", [Listener("tcp", "0.0.0.0", 8200, 42, "python.exe", r"C:\Python\python.exe")], [8200], Forwarding(), [])
        output = render(report)
        self.assertIn("监听端口（1 条）", output)
        self.assertIn("0.0.0.0:8200", output)
        self.assertIn("不结束进程", output)

    def test_no_listeners(self):
        report = Report("now", "PC", "0.1.0", [], [], Forwarding(), [])
        self.assertIn("未发现匹配的监听端口", render(report))


class CliTests(unittest.TestCase):
    def test_invalid_port(self):
        from portdoc.cli import build_parser

        with self.assertRaises(SystemExit) as raised:
            build_parser().parse_args(["65536"])
        self.assertEqual(raised.exception.code, 2)

    def test_filter_and_json(self):
        import io
        import json
        from portdoc.cli import main

        listener = Listener("tcp", "127.0.0.1", 8200, 1, "test.exe")
        with patch("portdoc.cli.collect_listeners", return_value=([listener], [])), patch(
            "portdoc.cli.collect_forwarding", return_value=Forwarding()
        ), patch("sys.stdout", new_callable=io.StringIO) as output:
            result = main(["8200", "--json"])
        report = json.loads(output.getvalue())
        self.assertEqual(result, 0)
        self.assertEqual(report["listeners"][0]["port"], 8200)

    def test_no_match_returns_two(self):
        import io
        from portdoc.cli import main

        with patch("portdoc.cli.collect_listeners", return_value=([], [])), patch(
            "portdoc.cli.collect_forwarding", return_value=Forwarding()
        ), patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(main(["65534"]), 2)


if __name__ == "__main__":
    unittest.main()
