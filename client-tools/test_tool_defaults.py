import os
import sys
import unittest

# tool.py importa const.config del launcher (carpeta de arriba)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tool import ClientToolsApp


class ToolDefaultsTest(unittest.TestCase):
    def test_incluir_launcher_viene_tildado(self):
        # Publicar suele ser para subir un launcher nuevo: destildado, Comparar
        # decía "No hay diferencias" aunque el launcher hubiera cambiado
        app = ClientToolsApp()
        app.withdraw()
        try:
            self.assertTrue(app.include_launcher.get())
        finally:
            app.destroy()


if __name__ == "__main__":
    unittest.main()
