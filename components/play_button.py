"""
Botón Jugar que además muestra el progreso de la verificación: el fondo se va
llenando de izquierda a derecha ("DESCARGANDO 34%").

Tiene la parte de la interfaz de CTkButton que usa el launcher: configure(text=,
state=, command=), cget("text" / "state") e invoke(). Las esquinas son redondas
solo a la izquierda: a la derecha va pegado el botón del engranaje.
"""
import tkinter

RADIUS = 8
TEXT_COLOR = "white"
TEXT_DISABLED = "#b9a6dd"
FONT = ("Arial", 11, "bold")


def _left_rounded(x1, y1, x2, y2, r):
    """Puntos de un rectángulo con las esquinas izquierdas redondeadas (polígono suavizado)."""
    r = max(0, min(r, (x2 - x1), (y2 - y1) / 2))
    return [x1 + r, y1, x2, y1, x2, y1, x2, y2, x2, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]


class PlayButton(tkinter.Canvas):
    def __init__(self, master, text, command, width, height, fg_color, hover_color,
                 fill_color, track_color, bg):
        super().__init__(master, width=width, height=height, bg=bg, highlightthickness=0,
                         bd=0, cursor="hand2")
        self._bw, self._bh = width, height
        self._text = text
        self._command = command
        self._state = "normal"
        self._colors = {"fg": fg_color, "hover": hover_color, "fill": fill_color,
                        "track": track_color}
        self._hover = False
        self._progress = None
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<ButtonRelease-1>", self._on_click)
        self._draw()

    @property
    def progress(self):
        return self._progress

    def set_progress(self, fraction):
        """fraction 0..1 (se recorta) o None para el botón lleno normal."""
        self._progress = None if fraction is None else max(0.0, min(1.0, float(fraction)))
        self._draw()

    def configure(self, cnf=None, **kw):
        changed = False
        for key, attr in (("text", "_text"), ("state", "_state"), ("command", "_command")):
            if key in kw:
                setattr(self, attr, kw.pop(key))
                changed = True
        if changed:
            self.config(cursor="hand2" if self._state == "normal" else "")
            self._draw()
        if cnf or kw:
            return super().configure(cnf, **kw)

    def cget(self, key):
        if key == "text":
            return self._text
        if key == "state":
            return self._state
        return super().cget(key)

    def invoke(self):
        if self._state == "normal" and self._command:
            return self._command()

    def _on_click(self, event):
        # Como un botón: cuenta solo si se suelta adentro
        if 0 <= event.x < self._bw and 0 <= event.y < self._bh:
            self.invoke()

    def _set_hover(self, value):
        self._hover = value
        self._draw()

    def _draw(self):
        self.delete("all")
        w, h = self._bw, self._bh
        if self._progress is None:
            color = self._colors["hover"] if self._hover and self._state == "normal" else self._colors["fg"]
            self.create_polygon(_left_rounded(0, 0, w, h, RADIUS), smooth=True, fill=color, outline="")
        else:
            self.create_polygon(_left_rounded(0, 0, w, h, RADIUS), smooth=True,
                                fill=self._colors["track"], outline="")
            filled = int(w * self._progress)
            if filled >= 2:
                self.create_polygon(_left_rounded(0, 0, filled, h, RADIUS), smooth=True,
                                    fill=self._colors["fill"], outline="")
        fg = TEXT_COLOR if self._state == "normal" or self._progress is not None else TEXT_DISABLED
        self.create_text(w / 2, h / 2, text=self._text, fill=fg, font=FONT)

    config = configure
