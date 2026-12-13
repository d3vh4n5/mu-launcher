import os
import sys
import unittest
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.event_schedule import corrected_now, format_wait, grouped, is_stale, parse_status, upcoming


def utc(text):
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


def ev(id_, duration, starts, label=None):
    return {"id": id_, "name": id_, "label": label, "durationMinutes": duration, "starts": starts}


class UpcomingTest(unittest.TestCase):
    def test_en_curso_primero_y_limite(self):
        now = utc("2026-12-13T01:05:00")
        evs = [ev("bc", 15, ["2026-12-13T01:00:00.000Z", "2026-12-13T03:00:00.000Z"]),
               ev("inv", 10, ["2026-12-13T01:15:00.000Z"], label="Red Dragon"),
               ev("cc", 10, ["2026-12-13T02:00:00.000Z"]),
               ev("ds", 20, ["2026-12-13T03:30:00.000Z"])]
        got = [(e["id"], s.isoformat(), live) for e, s, live in upcoming(evs, now)]
        self.assertEqual(got, [("bc", "2026-12-13T01:00:00+00:00", True),
                               ("inv", "2026-12-13T01:15:00+00:00", False),
                               ("cc", "2026-12-13T02:00:00+00:00", False)])

    def test_un_inicio_terminado_no_aparece(self):
        now = utc("2026-12-13T01:15:00")
        got = upcoming([ev("bc", 15, ["2026-12-13T01:00:00.000Z", "2026-12-13T03:00:00.000Z"])], now)
        self.assertEqual([(s.isoformat(), live) for _, s, live in got],
                         [("2026-12-13T03:00:00+00:00", False)])

    def test_empieza_justo_ahora_cuenta_como_en_curso(self):
        now = utc("2026-12-13T01:00:00")
        got = upcoming([ev("bc", 15, ["2026-12-13T01:00:00.000Z"])], now)
        self.assertTrue(got[0][2])

    def test_inicios_invalidos_se_ignoran(self):
        now = utc("2026-12-13T01:00:00")
        self.assertEqual(upcoming([ev("bc", 15, ["basura"])], now), [])


class GroupedTest(unittest.TestCase):
    NOW = utc("2026-12-13T01:05:00")

    def test_fijos_en_orden_y_desconocidos_afuera(self):
        evs = [ev("cc", 10, ["2026-12-13T02:00:00.000Z"]),
               ev("inv", 10, ["2026-12-13T01:15:00.000Z"], label="Red Dragon"),
               ev("bc", 15, ["2026-12-13T03:00:00.000Z"]),
               ev("xx", 10, ["2026-12-13T01:10:00.000Z"])]
        fixed, invasions = grouped(evs, self.NOW)
        self.assertEqual([e["id"] for e, _, _ in fixed], ["bc", "cc"])
        self.assertEqual([e["label"] for e, _, _ in invasions], ["Red Dragon"])

    def test_invasiones_en_curso_primero_y_sin_inicio_al_final(self):
        evs = [ev("inv", 10, ["2026-12-13T01:30:00.000Z"], label="A"),
               ev("inv", 10, ["2026-12-13T01:00:00.000Z"], label="B"),
               ev("inv", 10, [], label="C")]
        _, invasions = grouped(evs, self.NOW)
        self.assertEqual([e["label"] for e, _, _ in invasions], ["B", "A", "C"])
        self.assertEqual([live for _, _, live in invasions], [True, False, False])
        self.assertIsNone(invasions[2][1])

    def test_fijo_sin_inicio_aparece_con_none(self):
        fixed, _ = grouped([ev("bc", 15, [])], self.NOW)
        self.assertEqual(len(fixed), 1)
        self.assertEqual(fixed[0][1:], (None, False))


class CorrectedNowTest(unittest.TestCase):
    def test_reloj_local_atrasado(self):
        local_receive = datetime(2026, 12, 13, 9, 0, 0)
        local_now = local_receive + timedelta(minutes=1)
        self.assertEqual(corrected_now("2026-12-13T12:00:00.000Z", local_receive, local_now),
                         utc("2026-12-13T12:01:00"))

    def test_server_time_invalido_usa_el_reloj_local(self):
        local_now = datetime(2026, 12, 13, 9, 1, 0, tzinfo=timezone.utc)
        self.assertEqual(corrected_now("basura", local_now, local_now), local_now)


class FormatWaitTest(unittest.TestCase):
    def test_textos_por_idioma(self):
        self.assertEqual(format_wait(0, "Spn"), "ahora")
        self.assertEqual(format_wait(12, "Spn"), "en 12 min")
        self.assertEqual(format_wait(72, "Eng"), "in 1 h 12 min")
        self.assertEqual(format_wait(120, "Por"), "em 2 h")
        self.assertEqual(format_wait(5, "Xyz"), "en 5 min")  # idioma desconocido: español


class ParseStatusTest(unittest.TestCase):
    def test_rechaza_basura(self):
        self.assertIsNone(parse_status(None))
        self.assertIsNone(parse_status({"online": "si"}))
        self.assertIsNone(parse_status({"online": True, "players": 3, "serverTime": "x", "events": "no"}))

    def test_acepta_respuesta_valida_y_descarta_eventos_rotos(self):
        data = {"online": True, "players": None, "serverTime": "2026-12-13T12:00:00.000Z",
                "events": [ev("bc", 15, ["2026-12-13T13:00:00.000Z"]), {"id": "x"}]}
        parsed = parse_status(data)
        self.assertEqual(parsed["players"], None)
        self.assertEqual([e["id"] for e in parsed["events"]], ["bc"])


class IsStaleTest(unittest.TestCase):
    T0 = datetime(2026, 12, 12, 21, 0, tzinfo=timezone.utc)

    def test_respuesta_reciente_no_es_vieja(self):
        self.assertFalse(is_stale(self.T0, self.T0 + timedelta(minutes=2), 180))

    def test_sin_respuestas_nuevas_pasado_el_tope_es_vieja(self):
        # La API dejó de responder: no se puede seguir diciendo "Online"
        self.assertTrue(is_stale(self.T0, self.T0 + timedelta(minutes=3, seconds=1), 180))

    def test_sin_respuesta_nunca_es_vieja(self):
        self.assertFalse(is_stale(None, self.T0, 180))


if __name__ == "__main__":
    unittest.main()
