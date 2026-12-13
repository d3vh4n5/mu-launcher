"""
Puente entre los hilos de fondo y la ventana.

tkinter solo admite llamadas desde su propio hilo. Un hilo que llama a widget.after()
puede fallar ("main thread is not in main loop") o trabarse si la ventana se está
cerrando. Por eso los hilos dejan el trabajo en un buzón (una cola) y la ventana lo
vacía cada POLL_MS desde su hilo.

Uso: ui = ui_queue(widget) desde el hilo de tk (al armar la pantalla); después,
desde cualquier hilo, ui.post(funcion, *args).
"""
import queue

from utils.logger import logger

POLL_MS = 50
_ATTR = "_mu_ui_queue"


class UiQueue:
    def __init__(self, root, poll_ms=POLL_MS):
        self._root = root
        self._poll_ms = poll_ms
        self._queue = queue.SimpleQueue()
        self._closed = False
        self._after_id = root.after(poll_ms, self._pump)
        root.bind("<Destroy>", self._on_destroy, add="+")

    def post(self, fn, *args):
        """Agenda fn(*args) en el hilo de la ventana. Se puede llamar desde cualquier hilo."""
        if not self._closed:
            self._queue.put((fn, args))

    # ----------------------------------------------------- solo hilo de tkinter
    def _drain(self):
        while not self._closed:
            try:
                fn, args = self._queue.get_nowait()
            except queue.Empty:
                return
            try:
                fn(*args)
            except Exception as e:
                logger.error(f"Error al aplicar en la ventana un resultado de fondo: {e}", exc_info=True)

    def _pump(self):
        self._drain()
        if self._closed:
            return
        try:
            self._after_id = self._root.after(self._poll_ms, self._pump)
        except Exception:
            self._closed = True  # la ventana ya no existe

    def _on_destroy(self, event):
        if event.widget is not self._root or self._closed:
            return
        self._closed = True
        try:
            self._root.after_cancel(self._after_id)
        except Exception:
            pass


def ui_queue(widget):
    """El buzón de la ventana de widget (lo crea la primera vez). Llamar desde el hilo de tk."""
    root = widget._root()
    ui = getattr(root, _ATTR, None)
    if ui is None:
        ui = UiQueue(root)
        setattr(root, _ATTR, ui)
    return ui
