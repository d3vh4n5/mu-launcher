import hashlib
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import services.launcher_update_service as svc


class LauncherUpdateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.ready = d / "ready_launcher.exe"
        self.marker = d / "verify_after_update.json"
        self.patches = [
            mock.patch.object(svc, "READY_LAUNCHER_EXE", self.ready),
            mock.patch.object(svc, "VERIFY_AFTER_UPDATE", self.marker),
            mock.patch.object(svc, "CLIENT_DIR", d / "cliente"),
            mock.patch.object(svc, "ensure_runtime_dirs", lambda: None),
            mock.patch.object(svc, "_ensure_updater", lambda *a, **k: None),
        ]
        for p in self.patches:
            p.start()
        self.dest = d / "new_launcher.exe"

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_usa_el_launcher_pre_descargado_si_coincide(self):
        self.ready.write_bytes(b"nuevo")
        sha = hashlib.sha256(b"nuevo").hexdigest()
        self.assertTrue(svc._take_ready_launcher(sha.upper(), self.dest))
        self.assertEqual(self.dest.read_bytes(), b"nuevo")
        self.assertFalse(self.ready.exists())

    def test_descarta_el_pre_descargado_si_no_coincide(self):
        self.ready.write_bytes(b"viejo")
        self.assertFalse(svc._take_ready_launcher(hashlib.sha256(b"otro").hexdigest(), self.dest))
        self.assertFalse(self.ready.exists())
        self.assertFalse(self.dest.exists())

    def test_prepare_baja_una_sola_vez(self):
        sha = hashlib.sha256(b"nuevo").hexdigest()
        info = {"needUpdate": True, "version": "9.9.9", "launcherUrl": "https://x/launcher.exe",
                "launcherSha256": sha}
        calls = []

        def fake_download(url, dest, headers, *a, **k):
            calls.append(url)
            Path(dest).write_bytes(b"nuevo")

        with mock.patch.object(svc, "_download_file", fake_download):
            self.assertTrue(svc.prepare_launcher_update(info))
            self.assertTrue(svc.prepare_launcher_update(info))
        self.assertEqual(len(calls), 1)

    def test_prepare_no_hace_nada_sin_sha_o_sin_update(self):
        with mock.patch.object(svc, "_download_file") as dl:
            self.assertFalse(svc.prepare_launcher_update({"needUpdate": False}))
            self.assertFalse(svc.prepare_launcher_update(
                {"needUpdate": True, "launcherUrl": "https://x/launcher.exe"}))
            dl.assert_not_called()

    def test_marca_de_verificacion_es_de_un_uso(self):
        self.assertFalse(svc.consume_verify_after_update())
        svc.request_verify_after_update()
        self.assertTrue(svc.consume_verify_after_update())
        self.assertFalse(svc.consume_verify_after_update())

    def test_marca_de_jugar(self):
        svc.request_verify_after_update(then_play=True)
        self.assertEqual(svc.consume_verify_after_update(), svc.AFTER_UPDATE_PLAY)
        svc.request_verify_after_update()
        self.assertEqual(svc.consume_verify_after_update(), svc.AFTER_UPDATE_VERIFY)

    def test_marca_vieja_o_de_otra_carpeta_no_cuenta(self):
        svc.request_verify_after_update(client_dir=Path(self.tmp.name) / "otro")
        self.assertFalse(svc.consume_verify_after_update())
        self.marker.write_text(json.dumps({"client_dir": svc._client_key(svc.CLIENT_DIR),
                                           "time": time.time() - 3600}), encoding="utf-8")
        self.assertFalse(svc.consume_verify_after_update())
        self.assertFalse(self.marker.exists())


if __name__ == "__main__":
    unittest.main()
