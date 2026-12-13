"""
Estado del servidor, en el lugar que ocupaba el selector de servidor: una
tarjeta con un punto de color ("● Servidor online", el punto late suave).

Los eventos y la cantidad de jugadores están DESACTIVADOS (comentados abajo, con
"# [eventos]" / "# [jugadores]"). Así se veían:

    ● Online · 37 jugadores           21:34
    Blood Castle               en 12 min
    Devil Square            en 1 h 5 min
    Chaos Castle               ¡En curso!
    INVASIONES ───────────────────────────
    Skeleton King              en 41 min
    Red Dragon              en 2 h 10 min

Igual que la web: Blood Castle, Devil Square y Chaos Castle en orden fijo, y las
invasiones un renglón por tipo (en curso primero, después la más cercana).

Los horarios salen de Data/Event/*.dat del GameServer vía la API. Es solo
informativo: si la API no responde, dice "Estado no disponible" y no muestra
horarios. Nunca frena Jugar ni Reparar (la consulta corre en otro hilo).
"""
# import tkinter.font as tkfont  # [eventos]
from datetime import datetime, timezone
from tkinter import Frame, Label

import customtkinter as ctk

from const.colors import bg_color
from const.config import app_width, components_width, corner_radius, STATUS_REFRESH_MS
from const.texts import TEXTS
from services.api_service import ServerService
from utils.event_schedule import is_stale, parse_status
# from utils.event_schedule import corrected_now, format_wait, grouped  # [eventos]
from utils.periodic import run_periodically
from utils.state import AppState

# Alto fijo: el resto de la ventana no se mueve.
# Con eventos eran 186 (cabecera + 3 eventos + separador + 4 invasiones).
BOX_HEIGHT = 56
CARD_HEIGHT = 40
CARD_BG = "#120a1f"
BOX_BG = "#0d0716"  # [eventos] fondo del recuadro de eventos
TEXT_FG = "#e8e8e8"
DIM_FG = "#8c8c8c"
ONLINE_FG = "#2ecc71"
ONLINE_DIM = "#1b7a44"  # el punto online late entre los dos verdes
ONLINE_BORDER = "#1f5a3a"
OFFLINE_FG = "#ff4d4d"
OFFLINE_BORDER = "#6a2430"
NEUTRAL_BORDER = "#2a2238"
PULSE_MS = 900
LIVE_FG = "#ffa500"
LINE_FG = "#2a2238"
# WAIT_WIDTH = 96  # [eventos] px reservados a la derecha para "en 1 h 12 min"
REDRAW_MS = 30 * 1000
# Sin respuestas buenas por más de 2 consultas seguidas, se deja de mostrar lo
# último ("Online" de hace horas engaña justo cuando el VPS se cayó)
MAX_AGE_SECONDS = 2 * STATUS_REFRESH_MS / 1000
ROW_PADX = (app_width - components_width) // 2


# [eventos]
# def _fit(text, font, max_px):
#     """Recorta el texto con "…" para que entre en max_px."""
#     if font.measure(text) <= max_px:
#         return text
#     while text and font.measure(text + "…") > max_px:
#         text = text[:-1]
#     return text.rstrip() + "…"


def load_frame_status(parent, state: AppState):
    def txt(key, fallback=""):
        return TEXTS.get(state.lang.get(), TEXTS["Spn"]).get(key, fallback)

    box = Frame(parent, width=app_width, height=BOX_HEIGHT, bg=bg_color)
    box.pack_propagate(False)
    box.pack(fill="x")

    # Tarjeta: el borde toma el color del estado
    card = ctk.CTkFrame(box, width=components_width, height=CARD_HEIGHT, corner_radius=corner_radius,
                        fg_color=CARD_BG, border_width=1, border_color=NEUTRAL_BORDER,
                        bg_color=bg_color)
    card.place(relx=0.5, rely=0.5, anchor="center")
    card.pack_propagate(False)
    row = Frame(card, bg=CARD_BG)
    row.place(relx=0.5, rely=0.5, anchor="center")
    lbl_dot = Label(row, text="●", bg=CARD_BG, font=("Arial", 13))
    lbl_state = Label(row, bg=CARD_BG, fg=TEXT_FG, font=("Segoe UI", 11, "bold"))
    pulse = {"on": False, "bright": True}

    # [eventos] cabecera con hora y cuerpo con los eventos
    # header = Frame(box, bg=BOX_BG)
    # header.pack(fill="x", padx=ROW_PADX, pady=(8, 4))
    # lbl_clock = Label(header, bg=BOX_BG, fg=DIM_FG, font=("Arial", 9))
    # lbl_clock.pack(side="right")
    # body = Frame(box, bg=BOX_BG)
    # body.pack(fill="x")
    # name_font = tkfont.Font(family="Arial", size=9)
    # name_px = components_width - WAIT_WIDTH - 4

    # data: última respuesta válida; received_at: reloj local cuando llegó
    last = {"data": None, "received_at": None, "status": "loading"}

    # [eventos] "ahora" según el reloj del servidor
    # def now_utc():
    #     local = datetime.now(timezone.utc)
    #     if last["data"] is None:
    #         return local
    #     return corrected_now(last["data"]["serverTime"], last["received_at"], local)

    def pulse_loop():
        """El punto online late entre dos verdes; quieto si no está online."""
        try:
            if not box.winfo_exists():
                return
            if pulse["on"]:
                pulse["bright"] = not pulse["bright"]
                lbl_dot.config(fg=ONLINE_FG if pulse["bright"] else ONLINE_DIM)
            box.after(PULSE_MS, pulse_loop)
        except Exception:
            pass  # la ventana se cerró

    def render_header():
        data = last["data"]
        lbl_dot.pack_forget()
        lbl_state.pack_forget()
        if data is None:
            pulse["on"] = False
            key, fallback = (("status_loading", "Consultando el servidor...")
                             if last["status"] == "loading"
                             else ("status_unavailable", "Estado no disponible"))
            card.configure(border_color=NEUTRAL_BORDER)
            lbl_state.config(text=txt(key, fallback), fg=DIM_FG, font=("Segoe UI", 10))
            lbl_state.pack(side="left")
            return
        online = data["online"]
        pulse["on"] = online
        card.configure(border_color=ONLINE_BORDER if online else OFFLINE_BORDER)
        lbl_dot.config(fg=ONLINE_FG if online else OFFLINE_FG)
        text = (txt("server_online", "Servidor online") if online
                else txt("server_offline", "Servidor offline"))
        # [jugadores]
        # if data["players"] is not None:
        #     text += " · " + txt("status_players", "{n} jugadores").format(n=data["players"])
        lbl_dot.pack(side="left")
        lbl_state.config(text=text, fg=TEXT_FG, font=("Segoe UI", 11, "bold"))
        lbl_state.pack(side="left", padx=(6, 0))

    # [eventos]
    # def render_events(now):
    #     for child in body.winfo_children():
    #         child.destroy()
    #     data = last["data"]
    #     if data is None:
    #         return
    #     lang = state.lang.get()
    #     row_height = name_font.metrics("linespace") + 3

    #     def add_row(name, start, live):
    #         row = Frame(body, bg=BOX_BG, height=row_height)
    #         row.pack(fill="x", padx=ROW_PADX)
    #         Label(row, text=_fit(name, name_font, name_px), bg=BOX_BG, fg=TEXT_FG,
    #               font=name_font, anchor="w").place(x=0, rely=0.5, anchor="w", width=name_px)
    #         if live:
    #             wait_text, wait_fg = txt("event_live", "¡En curso!"), LIVE_FG
    #         elif start is None:
    #             wait_text, wait_fg = txt("event_unavailable", "no disponible"), DIM_FG
    #         else:
    #             minutes = -(-(start - now).total_seconds() // 60)  # redondeo hacia arriba
    #             wait_text, wait_fg = format_wait(int(minutes), lang), DIM_FG
    #         Label(row, text=wait_text, bg=BOX_BG, fg=wait_fg, font=name_font,
    #               anchor="e").place(relx=1.0, rely=0.5, anchor="e", width=WAIT_WIDTH)

    #     fixed, invasions = grouped(data["events"], now)
    #     for event, start, live in fixed:
    #         add_row(event["name"], start, live)
    #     if invasions:
    #         sep = Frame(body, bg=BOX_BG, height=row_height + 2)
    #         sep.pack(fill="x", padx=ROW_PADX)
    #         title = Label(sep, text=txt("invasions", "Invasiones").upper(), bg=BOX_BG, fg=DIM_FG,
    #                       font=("Arial", 7, "bold"))
    #         title.place(x=0, rely=0.6, anchor="w")
    #         Frame(sep, bg=LINE_FG, height=1).place(x=title.winfo_reqwidth() + 6, rely=0.6,
    #                                                 relwidth=1.0, width=-(title.winfo_reqwidth() + 6))
    #     for event, start, live in invasions:
    #         add_row(event.get("label") or event["name"], start, live)

    def render():
        if is_stale(last["received_at"], datetime.now(timezone.utc), MAX_AGE_SECONDS):
            last.update(data=None, received_at=None, status="error")
        render_header()
        # now = now_utc()  # [eventos]
        # render_events(now)

    def on_loaded(raw):
        parsed = parse_status(raw)
        if parsed is None:
            # Un refresco fallido no borra lo que ya se mostraba
            if last["data"] is None:
                last["status"] = "error"
                render()
            return
        last.update(data=parsed, received_at=datetime.now(timezone.utc), status="done")
        render()

    def redraw_loop():
        try:
            if not box.winfo_exists():
                return
            render()
            box.after(REDRAW_MS, redraw_loop)
        except Exception:
            pass  # la ventana se cerró

    state.lang.trace_add("write", lambda *args: render())
    render()
    box.after(REDRAW_MS, redraw_loop)
    box.after(PULSE_MS, pulse_loop)
    run_periodically(box, STATUS_REFRESH_MS, lambda: ServerService().fetch_status(), on_loaded,
                     first_delay_ms=0, name="status-fetch")
