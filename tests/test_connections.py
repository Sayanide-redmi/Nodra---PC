import tempfile
import unittest
from pathlib import Path

from blockconsole.connections import join_address, server_port


class ConnectionTests(unittest.TestCase):
    def test_default_port(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(server_port(folder), 25565)

    def test_custom_port(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "server.properties").write_text("server-port=18643\n", encoding="utf-8")
            self.assertEqual(server_port(folder), 18643)
            self.assertEqual(join_address("192.168.1.42", 18643), "192.168.1.42:18643")

    def test_invalid_port(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "server.properties").write_text("server-port=99999\n", encoding="utf-8")
            self.assertEqual(server_port(folder), 25565)
            self.assertEqual(join_address("localhost", 25565), "localhost")

