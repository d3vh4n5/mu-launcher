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
