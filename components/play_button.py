"""
Botón Jugar que además muestra el progreso de la verificación: el fondo se va
llenando de izquierda a derecha ("DESCARGANDO 34%").

Tiene la parte de la interfaz de CTkButton que usa el launcher: configure(text=,
state=, command=), cget("text" / "state") e invoke(). Las esquinas son redondas
solo a la izquierda: a la derecha va pegado el botón del engranaje.
"""
import tkinter

from const.config import corner_radius

RADIUS = corner_radius
TEXT_COLOR = "white"
TEXT_DISABLED = "#b9a6dd"
FONT = ("Arial", 11, "bold")


def draw_rounded(canvas, x1, x2, h, color, side="left", radius=RADIUS):
    """Rectángulo de x1 a x2 (alto h) con las esquinas de un lado redondeadas, con
    arcos de verdad: un polígono suavizado queda menos redondo que CTkFrame."""
    r = max(0, min(radius, x2 - x1, h // 2))
    d = 2 * r
    if side == "left":
        canvas.create_rectangle(x1 + r, 0, x2, h, fill=color, outline="")
        canvas.create_rectangle(x1, r, x1 + r + 1, h - r, fill=color, outline="")
        arcs = ((x1, 0, x1 + d, d, 90), (x1, h - d - 1, x1 + d, h - 1, 180))
    else:
        canvas.create_rectangle(x1, 0, x2 - r, h, fill=color, outline="")
        canvas.create_rectangle(x2 - r - 1, r, x2, h - r, fill=color, outline="")
        arcs = ((x2 - d - 1, 0, x2 - 1, d, 0), (x2 - d - 1, h - d - 1, x2 - 1, h - 1, 270))
    if r:
        for ax1, ay1, ax2, ay2, start in arcs:
            canvas.create_arc(ax1, ay1, ax2, ay2, start=start, extent=90, style="pieslice",
                              fill=color, outline="")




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
            draw_rounded(self, 0, w, h, color)
        else:
            draw_rounded(self, 0, w, h, self._colors["track"])
            filled = int(w * self._progress)
            if filled >= 2:
                draw_rounded(self, 0, filled, h, self._colors["fill"])
        fg = TEXT_COLOR if self._state == "normal" or self._progress is not None else TEXT_DISABLED
        self.create_text(w / 2, h / 2, text=self._text, fill=fg, font=FONT)

    config = configure
