"""Tests for PWA assets, mobile meta tags, headers, and server LAN/env options."""
import json, os, socket, struct, tempfile, threading, unittest
from pathlib import Path
from unittest import mock

from . import server

ROOT = Path(__file__).resolve().parent.parent


def raw_http_call(handler_cls, method, path):
    client, srv = socket.socketpair()
    req = f"{method} {path} HTTP/1.0\r\nHost: test\r\n\r\n".encode()
    t = threading.Thread(target=lambda: (handler_cls(srv, ("127.0.0.1", 0), None), srv.close()), daemon=True)
    t.start()
    client.sendall(req)
    client.shutdown(socket.SHUT_WR)
    chunks = []
    while True:
        buf = client.recv(65536)
        if not buf:
            break
        chunks.append(buf)
    client.close()
    t.join(timeout=5)
    head_raw, _, body = b"".join(chunks).partition(b"\r\n\r\n")
    lines = head_raw.decode("latin-1").splitlines()
    status = int(lines[0].split()[1])
    headers = {}
    for line in lines[1:]:
        k, _, v = line.partition(":")
        headers[k.strip().lower()] = v.strip()
    return status, headers, body


class MobilePwaServerTests(unittest.TestCase):
    def test_pwa_assets_headers_and_meta(self):
        with tempfile.TemporaryDirectory() as d:
            app_obj = server.App(Path(d) / "study.db", ROOT / "app" / "config.json")
            handler = server.make_handler(app_obj)

            status, headers, body = raw_http_call(handler, "GET", "/")
            self.assertEqual(status, 200)
            html = body.decode("utf-8")
            self.assertIn("viewport-fit=cover", html)
            self.assertIn('name="apple-mobile-web-app-capable" content="yes"', html)
            self.assertIn('name="mobile-web-app-capable" content="yes"', html)
            self.assertIn('name="apple-mobile-web-app-title" content="HanziPace"', html)
            self.assertIn('rel="apple-touch-icon" href="/icons/icon-180.png"', html)
            self.assertIn('rel="manifest" href="/manifest.webmanifest"', html)
            self.assertIn("HanziPace", html)
            self.assertIn('id="goal-pill"', html)

            status, headers, body = raw_http_call(handler, "GET", "/manifest.webmanifest")
            self.assertEqual(status, 200)
            self.assertEqual(headers.get("content-type"), "application/manifest+json; charset=utf-8")
            manifest = json.loads(body.decode("utf-8"))
            self.assertEqual(manifest["name"], "HanziPace")
            self.assertEqual(manifest["short_name"], "HanziPace")
            self.assertEqual(manifest["start_url"], "/")
            self.assertEqual(manifest["display"], "standalone")
            self.assertEqual(manifest["background_color"], "#f3f5f1")
            self.assertEqual(manifest["theme_color"], "#24705f")
            icons = {(ic["src"], ic["sizes"]): ic for ic in manifest["icons"]}
            self.assertEqual(icons[("/icons/icon-192.png", "192x192")]["purpose"], "any maskable")
            self.assertEqual(icons[("/icons/icon-512.png", "512x512")]["purpose"], "any maskable")

            status, headers, body = raw_http_call(handler, "GET", "/sw.js")
            self.assertEqual(status, 200)
            self.assertEqual(headers.get("service-worker-allowed"), "/")
            self.assertIn("CACHE", body.decode("utf-8"))

            for size in (180, 192, 512):
                status, headers, body = raw_http_call(handler, "GET", f"/icons/icon-{size}.png")
                self.assertEqual(status, 200)
                self.assertEqual(headers.get("content-type"), "image/png")
                self.assertEqual(body[:8], b"\x89PNG\r\n\x1a\n")
                w, h = struct.unpack(">II", body[16:24])
                self.assertEqual((w, h), (size, size))

    def test_lan_ip_fallback_when_offline(self):
        with mock.patch("socket.socket") as sock_cls, mock.patch("socket.getaddrinfo", side_effect=OSError("offline")):
            sock_cls.return_value.__enter__.return_value.connect.side_effect = OSError("network unreachable")
            self.assertIsNone(server.lan_ip())

    def test_server_host_port_env_and_lan_flag(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.dict(os.environ, {"HOST": "127.0.0.2", "PORT": "9876"}), \
                mock.patch.object(server, "ThreadingHTTPServer") as http_srv, \
                mock.patch.object(server, "lan_ip", return_value="192.168.1.42"), \
                mock.patch.object(server.signal, "signal"):
            http_srv.return_value.serve_forever.side_effect = KeyboardInterrupt
            with mock.patch("sys.argv", ["server", "--db", str(Path(d) / "study.db")]):
                with self.assertRaises(KeyboardInterrupt):
                    server.main()
            self.assertEqual(http_srv.call_args[0][0], ("127.0.0.2", 9876))

            http_srv.reset_mock()
            with mock.patch("sys.argv", ["server", "--db", str(Path(d) / "study.db"), "--lan"]):
                with self.assertRaises(KeyboardInterrupt):
                    server.main()
            self.assertEqual(http_srv.call_args[0][0], ("0.0.0.0", 9876))


if __name__ == "__main__":
    unittest.main()
