"""
Estado del servidor y próximos eventos (GET /api/v2/launcher/status). Sin interfaz.

Los horarios salen de Data/Event/*.dat del GameServer y llegan como instantes
UTC: acá solo se comparan contra "ahora" (corregido con la hora del servidor,
por si el reloj de la PC del jugador está corrido).
"""
from datetime import datetime, timedelta, timezone

WAIT_TEXTS = {
    "Spn": {"now": "ahora", "min": "en {m} min", "h": "en {h} h", "h_min": "en {h} h {m} min"},
    "Eng": {"now": "now", "min": "in {m} min", "h": "in {h} h", "h_min": "in {h} h {m} min"},
    "Por": {"now": "agora", "min": "em {m} min", "h": "em {h} h", "h_min": "em {h} h {m} min"},
}


def parse_iso(text):
    """Instante ISO ("...Z") como datetime UTC, o None si no es válido."""
    if not isinstance(text, str):
        return None
    try:
        value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _valid_event(event):
    return (isinstance(event, dict)
            and isinstance(event.get("id"), str)
            and isinstance(event.get("name"), str)
            and isinstance(event.get("durationMinutes"), (int, float))
            and isinstance(event.get("starts"), list))


def parse_status(data):
    """La respuesta de la API si tiene la forma esperada (sin los eventos rotos); si no, None."""
    if not isinstance(data, dict):
        return None
    players = data.get("players")
    if (not isinstance(data.get("online"), bool)
            or not (players is None or (isinstance(players, int) and not isinstance(players, bool)))
            or not isinstance(data.get("serverTime"), str)
            or not isinstance(data.get("events"), list)):
        return None
    return {**data, "events": [e for e in data["events"] if _valid_event(e)]}


def corrected_now(server_time_iso, received_at, local_now):
    """"Ahora" según el servidor: hora que mandó + lo que pasó en el reloj local desde entonces."""
    server = parse_iso(server_time_iso)
    if server is None:
        return local_now
    return server + (local_now - received_at)


def is_stale(received_at, local_now, max_age_seconds):
    """La última respuesta buena es más vieja que el tope (la API dejó de responder)."""
    if received_at is None:
        return False
    return (local_now - received_at).total_seconds() > max_age_seconds


def upcoming(events, now, limit=3):
    """
    Los próximos inicios entre todos los eventos: [(evento, inicio, en_curso)].
    Primero los en curso, después por inicio. Un evento aparece una sola vez.
    """
    rows = []
    for event in events:
        duration = timedelta(minutes=event["durationMinutes"])
        starts = sorted(s for s in map(parse_iso, event["starts"]) if s is not None)
        live = next((s for s in starts if s <= now < s + duration), None)
        if live is not None:
            rows.append((event, live, True))
            continue
        nxt = next((s for s in starts if s > now), None)
        if nxt is not None:
            rows.append((event, nxt, False))
    rows.sort(key=lambda row: (not row[2], row[1]))
    return rows[:limit]


def format_wait(minutes, lang):
    """"en 12 min", "en 1 h 12 min", "en 2 h", "ahora" (y en Eng / Por)."""
    texts = WAIT_TEXTS.get(lang, WAIT_TEXTS["Spn"])
    if minutes < 1:
        return texts["now"]
    h, m = divmod(int(minutes), 60)
    if not h:
        return texts["min"].format(m=m)
    return texts["h_min"].format(h=h, m=m) if m else texts["h"].format(h=h)
