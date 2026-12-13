"""Los hilos de fondo no tocan tkinter: dejan el trabajo en un buzón que vacía la ventana."""
import threading
import time
import tkinter
import unittest


def pump_until(root, cond, timeout=3.0):
    end = time.monotonic() + timeout
    while not cond() and time.monotonic() < end:
        root.update()
        time.sleep(0.005)
    return cond()


class AfterSpy:
    """Anota desde qué hilo se llama a root.after."""

    def __init__(self, root):
        self.threads = []
        self._orig = root.after

        def spy(*args, **kwargs):
            self.threads.append(threading.current_thread())
            return self._orig(*args, **kwargs)
        root.after = spy

    def from_other_threads(self):
        main = threading.main_thread()
        return [t for t in self.threads if t is not main]


class UiQueueTest(unittest.TestCase):
    def setUp(self):
        self.root = tkinter.Tk()
        self.root.withdraw()

    def tearDown(self):
        try:
            self.root.destroy()
        except tkinter.TclError:
            pass

    def test_lo_que_manda_un_hilo_corre_en_el_hilo_de_la_ventana(self):
        from utils.ui_thread import ui_queue
        ui = ui_queue(self.root)
        ran_in = []
        spy = AfterSpy(self.root)
        worker = threading.Thread(target=lambda: ui.post(lambda x: ran_in.append((threading.current_thread(), x)), 7))
        worker.start()
        worker.join()
        self.assertTrue(pump_until(self.root, lambda: ran_in))
        self.assertEqual(ran_in, [(threading.main_thread(), 7)])
        self.assertEqual(spy.from_other_threads(), [])

    def test_un_error_en_una_tarea_no_frena_las_siguientes(self):
        from utils.ui_thread import ui_queue
        ui = ui_queue(self.root)
        ran = []
        ui.post(lambda: 1 / 0)
        ui.post(lambda: ran.append("ok"))
        self.assertTrue(pump_until(self.root, lambda: ran))

    def test_mismo_buzon_para_la_ventana_y_sus_hijos(self):
        from utils.ui_thread import ui_queue
        child = tkinter.Frame(self.root)
        self.assertIs(ui_queue(child), ui_queue(self.root))

    def test_mandar_con_la_ventana_cerrada_no_falla(self):
        from utils.ui_thread import ui_queue
        ui = ui_queue(self.root)
        self.root.destroy()
        ui.post(lambda: None)  # no debe tirar


class PeriodicTest(unittest.TestCase):
    def setUp(self):
        self.root = tkinter.Tk()
        self.root.withdraw()

    def tearDown(self):
        self.root.destroy()

    def test_el_resultado_se_aplica_sin_que_el_hilo_toque_la_ventana(self):
        from utils.periodic import run_periodically
        spy = AfterSpy(self.root)
        work_in, result_in = [], []

        def work():
            work_in.append(threading.current_thread())
            return 42

        run_periodically(self.root, 60_000, work,
                         lambda r: result_in.append((threading.current_thread(), r)), first_delay_ms=1)
        self.assertTrue(pump_until(self.root, lambda: result_in))
        self.assertIsNot(work_in[0], threading.main_thread())
        self.assertEqual(result_in, [(threading.main_thread(), 42)])
        self.assertEqual(spy.from_other_threads(), [])


if __name__ == "__main__":
    unittest.main()
