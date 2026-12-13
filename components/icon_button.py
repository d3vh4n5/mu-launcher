"""
Botón cuadrado con un ícono de la fuente de íconos de Windows (el engranaje de
Opciones). Va pegado a la derecha de Jugar: esquinas redondas solo a la derecha,
con el mismo radio.
"""
import tkinter
import tkinter.font as tkfont

from components.play_button import RADIUS, draw_rounded

SETTINGS_GLYPH = ""  # "Configuración" en Segoe Fluent Icons / Segoe MDL2 Assets
ICON_FONTS = ("Segoe Fluent Icons", "Segoe MDL2 Assets")  # Windows 11 / Windows 10
FALLBACK_TEXT = "⚙"
ICON_COLOR = "white"


def _icon_font(root):
    families = set(tkfont.families(root))
    return next((f for f in ICON_FONTS if f in families), None)


class IconButton(tkinter.Canvas):
    def __init__(self, master, glyph, command, width, height, fg_color, hover_color, bg,
                 size=15, divider_color=None):
        """divider_color: línea fina a la izquierda (separa del botón pegado)."""
        super().__init__(master, width=width, height=height, bg=bg, highlightthickness=0,
                         bd=0, cursor="hand2")
        self._bw, self._bh = width, height
        self._command = command
        self._colors = (fg_color, hover_color)
        self._divider = divider_color
        self._hover = False
        family = _icon_font(self)
        self._text = glyph if family else FALLBACK_TEXT
        self._font = (family, size) if family else ("Segoe UI Symbol", size)
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<ButtonRelease-1>", self._on_click)
        self._draw()

    def invoke(self):
        if self._command:
            return self._command()

    def _on_click(self, event):
        if 0 <= event.x < self._bw and 0 <= event.y < self._bh:
            self.invoke()

    def _set_hover(self, value):
        self._hover = value
        self._draw()

    def _draw(self):
        self.delete("all")
        draw_rounded(self, 0, self._bw, self._bh, self._colors[1 if self._hover else 0],
                     side="right", radius=RADIUS)
        if self._divider:
            self.create_line(0, 8, 0, self._bh - 8, fill=self._divider)
        self.create_text(self._bw / 2, self._bh / 2, text=self._text, fill=ICON_COLOR,
                         font=self._font)
