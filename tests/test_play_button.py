import os
import sys
import tkinter
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from components.play_button import PlayButton


class PlayButtonTest(unittest.TestCase):
    def setUp(self):
        self.root = tkinter.Tk()
        self.root.withdraw()
        self.calls = []
        self.btn = PlayButton(self.root, text="JUGAR", command=lambda: self.calls.append(1),
                              width=210, height=40, fg_color="#5b2a9e", hover_color="#7a45c4",
                              fill_color="#5b2a9e", track_color="#2a1f3d", bg="black")

    def tearDown(self):
        self.root.destroy()

    def test_invoke_respeta_el_estado(self):
        self.btn.invoke()
        self.assertEqual(len(self.calls), 1)
        self.btn.configure(state="disabled")
        self.btn.invoke()
        self.assertEqual(len(self.calls), 1)

    def test_text_y_cget(self):
        self.btn.configure(text="ACTUALIZAR Y JUGAR")
        self.assertEqual(self.btn.cget("text"), "ACTUALIZAR Y JUGAR")
        self.assertEqual(self.btn.cget("state"), "normal")

    def test_progreso_se_recorta(self):
        self.btn.set_progress(1.7)
        self.assertEqual(self.btn.progress, 1.0)
        self.btn.set_progress(-1)
        self.assertEqual(self.btn.progress, 0.0)
        self.btn.set_progress(None)
        self.assertIsNone(self.btn.progress)


class IconButtonTest(unittest.TestCase):
    def test_invoke_llama_al_comando(self):
        from components.icon_button import IconButton, SETTINGS_GLYPH
        root = tkinter.Tk()
        root.withdraw()
        try:
            calls = []
            btn = IconButton(root, glyph=SETTINGS_GLYPH, command=lambda: calls.append(1),
                             width=40, height=40, fg_color="#5b2a9e", hover_color="#7a45c4",
                             bg="black")
            btn.invoke()
            self.assertEqual(calls, [1])
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
