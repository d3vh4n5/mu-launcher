import hashlib
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.client_files import ManifestItemError, client_matches, needs_download, save_verified


def item(path, content):
    return {"path": path, "size": len(content), "sha256": hashlib.sha256(content).hexdigest()}


class ClientFilesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name
        os.makedirs(os.path.join(self.dir, "Data"))
        with open(os.path.join(self.dir, "Data", "a.bmd"), "wb") as f:
            f.write(b"hola")

    def tearDown(self):
        self._tmp.cleanup()

    def test_cliente_igual_al_publicado(self):
        self.assertTrue(client_matches({"files": [item("Data/a.bmd", b"hola")]}, self.dir))

    def test_archivo_faltante(self):
        self.assertFalse(client_matches({"files": [item("Data/b.bmd", b"x")]}, self.dir))

    def test_mismo_tamano_distinto_contenido(self):
        self.assertFalse(client_matches({"files": [item("Data/a.bmd", b"chau")]}, self.dir))

    def test_distinto_tamano(self):
        self.assertTrue(needs_download(item("Data/a.bmd", b"hola mundo"), self.dir))

    def test_sin_tamano_y_sha_en_mayusculas(self):
        i = item("Data/a.bmd", b"hola")
        del i["size"]
        i["sha256"] = i["sha256"].upper()
        self.assertFalse(needs_download(i, self.dir))

    def test_manifest_vacio(self):
        self.assertTrue(client_matches({"files": []}, self.dir))

    def test_guarda_descarga_valida_y_crea_carpeta(self):
        i = item("Data/Nueva/c.bmd", b"nuevo")
        save_verified(i, b"nuevo", self.dir)
        self.assertFalse(needs_download(i, self.dir))

    def test_descarga_danada_no_pisa_el_archivo(self):
        with self.assertRaises(ManifestItemError):
            save_verified(item("Data/a.bmd", b"chau"), b"cha", self.dir)
        with open(os.path.join(self.dir, "Data", "a.bmd"), "rb") as f:
            self.assertEqual(f.read(), b"hola")


if __name__ == "__main__":
    unittest.main()


class GameRunningTest(unittest.TestCase):
    def test_detecta_el_juego_de_esta_carpeta(self):
        from services.client_files import game_running
        base = os.path.abspath("cliente")
        otro = os.path.abspath("otro")
        self.assertTrue(game_running(base, [{"name": "main.exe", "exe": os.path.join(base, "main.exe")}]))
        self.assertTrue(game_running(base, [{"name": "MAIN.EXE", "exe": os.path.join(base.upper(), "main.exe")}]))
        self.assertFalse(game_running(base, [{"name": "main.exe", "exe": os.path.join(otro, "main.exe")}]))
        self.assertFalse(game_running(base, [{"name": "main.exe", "exe": None}]))
        self.assertFalse(game_running(base, [{"name": "launcher.exe", "exe": os.path.join(base, "launcher.exe")}]))


class DownloadSessionTest(unittest.TestCase):
    def test_reintenta_si_el_servidor_no_responde(self):
        import http.server, threading
        from services.client_files import download_session
        calls = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                calls.append(1)
                self.send_response(503 if len(calls) < 3 else 200)
                self.end_headers()
                self.wfile.write(b"ok")
            def log_message(self, *a):
                pass

        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            s = download_session("k")
            s.adapters["http://"].max_retries.backoff_factor = 0
            r = s.get(f"http://127.0.0.1:{srv.server_port}/x", timeout=5)
            self.assertEqual((r.status_code, len(calls)), (200, 3))
        finally:
            srv.shutdown()


class VerifiedMarkTest(unittest.TestCase):
    def test_la_marca_es_de_cada_carpeta(self):
        from utils import launcher_settings as ls
        store = {}
        ls._get = lambda name, default=None: store.get(name, default)
        ls._set = lambda name, value, *a: store.__setitem__(name, value)
        ls.set_verified_manifest_hash("abc", "C:/Juego/A")
        self.assertEqual(ls.get_verified_manifest_hash("c:/juego/a"), "abc")
        self.assertIsNone(ls.get_verified_manifest_hash("C:/Juego/B"))


class HashCacheTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name
        self.file = os.path.join(self.dir, "a.bmd")
        with open(self.file, "wb") as f:
            f.write(b"hola")

    def tearDown(self):
        self._tmp.cleanup()

    def test_no_relee_si_no_cambio_y_persiste(self):
        from services import client_files as cf
        cache_path = os.path.join(self.dir, "cache.json")
        cache = cf.HashCache(cache_path)
        self.assertEqual(cache.sha256(self.file), hashlib.sha256(b"hola").hexdigest())
        cache.save()
        calls = []
        original = cf.sha256_file
        cf.sha256_file = lambda p: calls.append(p) or original(p)
        try:
            again = cf.HashCache(cache_path)
            again.sha256(self.file)
            self.assertEqual(calls, [])
            # Cambia el archivo (tamaño y fecha): se recalcula
            with open(self.file, "wb") as f:
                f.write(b"chau!")
            self.assertEqual(again.sha256(self.file), hashlib.sha256(b"chau!").hexdigest())
            self.assertEqual(len(calls), 1)
        finally:
            cf.sha256_file = original

    def test_reparar_ignora_la_cache(self):
        # Archivo corrupto con el mismo tamaño y fecha: solo force lo detecta
        from services import client_files as cf
        cache = cf.HashCache()
        st = os.stat(self.file)
        good = hashlib.sha256(b"hola").hexdigest()
        with open(self.file, "wb") as f:
            f.write(b"hoXa")
        os.utime(self.file, ns=(st.st_atime_ns, st.st_mtime_ns))
        cache.remember(self.file, good, st)
        item = {"path": "a.bmd", "size": 4, "sha256": good}
        self.assertFalse(cf.needs_download(item, self.dir, cache))
        self.assertTrue(cf.needs_download(item, self.dir, cache, force=True))
        # Y la caché queda corregida para la próxima verificación normal
        self.assertTrue(cf.needs_download(item, self.dir, cache))

    def test_cache_rota_empieza_vacia(self):
        from services.client_files import HashCache
        cache_path = os.path.join(self.dir, "cache.json")
        with open(cache_path, "w") as f:
            f.write("{no es json")
        self.assertEqual(HashCache(cache_path).sha256(self.file), hashlib.sha256(b"hola").hexdigest())


class GameOptionsStateTest(unittest.TestCase):
    """Usuario (ID) y colores (ColorDepth) del registro del juego, como el launcher viejo."""

    def setUp(self):
        import tkinter
        from utils import state as st
        self.st = st
        self.root = tkinter.Tk()
        self.root.withdraw()
        self.values = {}
        self.written = []
        self._orig = (st.get_registry_value, st.set_reg_dword)
        st.get_registry_value = lambda k: self.values.get(k, False)
        st.set_reg_dword = lambda name, value, reg_type="REG_DWORD": self.written.append((name, value, reg_type))

    def tearDown(self):
        self.st.get_registry_value, self.st.set_reg_dword = self._orig
        self.root.destroy()

    def test_lee_usuario_y_colores(self):
        self.values.update({"ID": "juan", "ColorDepth": 0})
        state = self.st.AppState()
        self.assertEqual(state.user_id.get(), "juan")
        self.assertEqual(state.color_depth.get(), 16)
        self.values.clear()
        state = self.st.AppState()
        self.assertEqual(state.user_id.get(), "")
        self.assertEqual(state.color_depth.get(), 32)

    def test_guarda_usuario_recortado_y_colores(self):
        state = self.st.AppState()
        state.user_id.set("  juan  ")
        state.color_depth.set(16)
        state.save_all()
        self.assertIn(("ID", "juan", "REG_SZ"), self.written)
        self.assertIn(("ColorDepth", 0, "REG_DWORD"), self.written)
        self.written.clear()
        state.color_depth.set(32)
        state.save_all()
        self.assertIn(("ColorDepth", 1, "REG_DWORD"), self.written)
        self.assertEqual(state.user_id.get(), "juan")  # queda lo que se guardó

    def test_releer_toma_el_usuario_que_guardo_el_juego(self):
        # Launcher abierto desde antes; main.exe guarda otro usuario; se abre Opciones
        self.values.update({"ID": "viejo", "ColorDepth": 1})
        state = self.st.AppState()
        self.values.update({"ID": "nuevo", "ColorDepth": 0})
        state.reload_game_account()
        state.save_all()
        self.assertIn(("ID", "nuevo", "REG_SZ"), self.written)
        self.assertIn(("ColorDepth", 0, "REG_DWORD"), self.written)


class VerifyRunsTest(unittest.TestCase):
    def test_reparar_con_una_verificacion_en_curso_queda_en_espera(self):
        from components.frame_update import VerifyRuns
        runs = VerifyRuns()
        self.assertTrue(runs.request(repair=False))   # arranca
        self.assertFalse(runs.request(repair=True))   # ocupado: no arranca otra
        self.assertTrue(runs.finish())                # al terminar, arranca la reparación
        self.assertTrue(runs.busy)                    # sin hueco para que se cuele otra
        self.assertFalse(runs.finish())               # terminó la reparación: nada pendiente
        self.assertFalse(runs.busy)

    def test_reparar_no_busca_launcher_nuevo(self):
        # Si se actualizara el launcher, el nuevo haría una verificación normal y
        # diría "actualizado" sin haber reparado
        from components.frame_update import UpdatePanel
        calls = []
        panel = UpdatePanel(lambda *a, **k: calls.append((a, k)), lambda: False,
                            lambda cb: None, lambda: "JUGAR")
        panel.repair()
        self.assertEqual(calls, [((None, False), {"repair": True})])


class FakeResponse:
    def __init__(self, status, body):
        self.status_code = status
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)

    def iter_content(self, size):
        for i in range(0, len(self.body), 3):
            yield self.body[i:i + 3]


class FakeSession:
    def __init__(self, status, body):
        self.response = FakeResponse(status, body)

    def get(self, url, timeout=None, stream=False):
        return self.response


class DownloadVerifiedTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name
        self.target = os.path.join(self.dir, "Data", "a.bmd")
        os.makedirs(os.path.dirname(self.target))
        with open(self.target, "wb") as f:
            f.write(b"viejo")

    def tearDown(self):
        self._tmp.cleanup()

    def test_baja_por_partes_y_cuenta_bytes(self):
        from services.client_files import download_verified
        got = []
        ok = download_verified(FakeSession(200, b"contenido nuevo"), "u", item("Data/a.bmd", b"contenido nuevo"),
                               self.dir, on_bytes=got.append)
        self.assertTrue(ok)
        self.assertEqual(sum(got), len(b"contenido nuevo"))
        with open(self.target, "rb") as f:
            self.assertEqual(f.read(), b"contenido nuevo")
        self.assertFalse(os.path.exists(self.target + ".part"))

    def test_descarga_danada_no_pisa_y_borra_el_part(self):
        from services.client_files import download_verified
        with self.assertRaises(ManifestItemError):
            download_verified(FakeSession(200, b"basura"), "u", item("Data/a.bmd", b"bueno"), self.dir)
        with open(self.target, "rb") as f:
            self.assertEqual(f.read(), b"viejo")
        self.assertFalse(os.path.exists(self.target + ".part"))

    def test_404_devuelve_false(self):
        from services.client_files import download_verified
        self.assertFalse(download_verified(FakeSession(404, b""), "u", item("Data/a.bmd", b"x"), self.dir))


class RemoveDeletedTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self._tmp.name, "cliente")
        os.makedirs(os.path.join(self.dir, "Data"))
        for name in ("Data/viejo.bmd", "Data/sigue.bmd", "main.exe", "launcher.exe"):
            with open(os.path.join(self.dir, name), "wb") as f:
                f.write(b"x")
        with open(os.path.join(self._tmp.name, "afuera.txt"), "wb") as f:
            f.write(b"x")

    def tearDown(self):
        self._tmp.cleanup()

    def exists(self, rel):
        return os.path.exists(os.path.join(self.dir, rel))

    def test_borra_solo_lo_obsoleto(self):
        from services.client_files import remove_deleted
        manifest = {
            "files": [item("Data/sigue.bmd", b"x")],
            "deleted": ["Data/viejo.bmd", "data/SIGUE.bmd", "main.exe", "launcher.exe",
                        "../afuera.txt", "C:/Windows/notepad.exe", "no/existe.bmd"],
        }
        removed, failed = remove_deleted(manifest, self.dir)
        self.assertEqual(removed, ["Data/viejo.bmd"])
        self.assertFalse(self.exists("Data/viejo.bmd"))
        for rel in ("Data/sigue.bmd", "main.exe", "launcher.exe"):
            self.assertTrue(self.exists(rel), rel)
        self.assertTrue(os.path.exists(os.path.join(self._tmp.name, "afuera.txt")))
        self.assertEqual(sorted(failed), ["../afuera.txt", "C:/Windows/notepad.exe"])

    def test_sin_deleted_no_hace_nada(self):
        from services.client_files import remove_deleted
        self.assertEqual(remove_deleted({"files": []}, self.dir), ([], []))


class ResolveInsideTest(unittest.TestCase):
    def test_rechaza_rutas_fuera_del_cliente(self):
        from services.client_files import UnsafePathError, resolve_inside
        base = os.path.abspath("cliente")
        self.assertEqual(resolve_inside(base, "Data/a.bmd"), os.path.join(base, "Data", "a.bmd"))
        for bad in ("../x", "Data/../../x", "C:/x", "/x", "\\\\server\\share\\x", "", "."):
            with self.assertRaises(UnsafePathError, msg=bad):
                resolve_inside(base, bad)


class VolumeStateTest(unittest.TestCase):
    def test_volumen_cero_no_vuelve_a_cinco(self):
        import tkinter
        from utils import state as st
        root = tkinter.Tk()
        root.withdraw()
        try:
            values = {"VolumeLevel": 0}
            original = st.get_registry_value
            st.get_registry_value = lambda k: values.get(k, False)
            try:
                self.assertEqual(st.AppState().volume.get(), 0)
                values.pop("VolumeLevel")
                self.assertEqual(st.AppState().volume.get(), 5)
            finally:
                st.get_registry_value = original
        finally:
            root.destroy()
