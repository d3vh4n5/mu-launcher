from tkinter import Tk, Label, Frame
import tkinter
import customtkinter as ctk
from components.frame_lang import load_frame_lang
from components.frame_update import (load_frame_update, RESULT_OK, RESULT_OFFLINE,
                                     RESULT_GAME_RUNNING, RESULT_LAUNCHER_UPDATE)
from components.frame_window import load_frame_window
from components.frame_audio import load_frame_audio
# Selector de servidor desactivado: hay un solo servidor y el lugar se usa para otra cosa.
# Para volver a mostrarlo, descomentar esto y el bloque "SELECTOR DE SERVIDOR" de abajo.
# from components.frame_server import load_frame_server
from components.frame_news import load_frame_news
from components.frame_status import load_frame_status
from components.play_button import PlayButton
from components.icon_button import IconButton, SETTINGS_GLYPH
from const.config import PROJECT_NAME
from assets.imagenes_launcher_data import HERO
from assets.title_data import TITLE
from utils.window_icon import set_window_icon
from services.client_files import game_running
from functions.functions import abrir_enlace, launch_game
from utils.image_converter import get_image_from_base64
import pywinstyles
from utils.state import AppState
from utils.styles import style
from const.colors import bg_color, primary_color, primary_color_light, primary_color_dark
from const.config import app_width,app_heigh, VERSION, components_width, REGISTER_URL
from const.texts import TEXTS
from views.options_window import Options
from utils.tray import TrayIcon
from utils.process import listen_for_show_requests
from utils.launcher_settings import CLOSE_TO_TRAY, tray_hint_shown, set_tray_hint_shown
from utils.periodic import run_periodically
from utils.ui_thread import ui_queue
from utils.logger import logger
from services.launcher_update_service import (fetch_launcher_info, check_and_update_launcher,
                                              prepare_launcher_update, request_verify_after_update,
                                              consume_verify_after_update, AFTER_UPDATE_PLAY)
from updater import trigger_launcher_update
from const.config import UPDATE_CHECK_MS
from tkinter import messagebox
from pathlib import Path
import threading

class App():
    def __init__(self, register_url=None):
        # =========================
        # UI
        # =========================
        ctk.set_appearance_mode("dark")
        ctk.set_widget_scaling(1.0)  # Los widgets no se agrandan por el zoom de Windows
        ctk.set_window_scaling(1.0)  # La ventana mantiene su tamaño exacto en píxeles
        root = ctk.CTk()
        #root.overrideredirect(True) #Elimina la barra de ventana
        root.title(PROJECT_NAME)

        x = root.winfo_screenmmwidth() *  2
        y = int(root.winfo_screenheight() * 0.3)
        root.geometry(f"{app_width}x{app_heigh}+"+ str(x) + '+' + str(y))
        root.resizable(False, False)
        
        # El ícono se escribe en la carpeta temporal del usuario, no en la del cliente
        # (en Program Files no habría permiso de escritura)
        set_window_icon(root)
        style(root)
        root.config(bg=bg_color)
        root.attributes("-alpha", 0.9)

        #Creo el estado de la app
        state = AppState()

        # --- Cargar y usar un logo (ejemplo) ---
        # Puedes ajustar el tamaño o no pasarlo si quieres el tamaño original
        logo_mu_image_tk = get_image_from_base64(HERO, size=(app_width, 150))
        logo_label = Label(root, image=logo_mu_image_tk, bd=0) # bd=0 para que no tenga borde
        logo_label.pack(pady=0) # Ejemplo de posicionamiento

        
        # Titulo: logo + "Mu Campana" en Cinzel con degradado, como la marca de la web
        # (imagen generada por tools/render_title.py)
        title_image = get_image_from_base64(TITLE)
        title_label = Label(root, image=title_image, bd=0, bg=bg_color)
        title_label.image = title_image  # que no lo borre el recolector
        title_label.pack(pady=(6, 8))

        # xxxxxxxxxxxxxxxxx
        # Botón jugar
        # xxxxxxxxxxxxxxxxx
        btn_container = ctk.CTkFrame(root, fg_color="black")
        

        frame_btn_play = ctk.CTkFrame(btn_container, width=210, height=40, fg_color="black")
        frame_btn_play.grid(row=0, column=0)
        frame_btn_play.pack_propagate(False)
        
        btn_play = PlayButton(
            frame_btn_play,
            text=TEXTS[state.lang.get()]["play"],
            command=None,
            width=210,
            height=40,
            fg_color=primary_color,
            hover_color=primary_color_light,
            fill_color=primary_color,
            track_color="#2a1f3d",
            bg="black",
        )

        # Jugar = verificar y actualizar el cliente, y recién después abrir main.exe
        update_panel = {"panel": None}
        ui = ui_queue(root)  # los hilos de fondo avisan por acá, nunca con root.after()
        play_requested = {"value": False}

        def play():
            panel = update_panel["panel"]
            if panel is None:
                return
            # Con un cliente ya abierto no se pueden reemplazar sus archivos: si el
            # cliente está al día se abre otra ventana; si hay una actualización, no
            # (no se juega con versiones mezcladas): hay que cerrar todo y actualizar.
            if game_running():
                btn_play.configure(state="disabled", text=get_txt("verifying_btn", "VERIFICANDO"))

                def on_checked(up_to_date):
                    if not panel.busy:
                        btn_play.configure(state="normal", text=panel.idle_text())
                    if up_to_date is False:
                        logger.info("Segunda ventana bloqueada: hay una actualización del cliente.")
                        messagebox.showwarning(PROJECT_NAME, get_txt("second_client_blocked"), parent=root)
                        return
                    if up_to_date is None:
                        # Sin servidor no se puede saber: se abre igual
                        logger.warning("No se pudo consultar el manifest: se abre otra ventana igual.")
                    else:
                        logger.info("Ya hay un main.exe abierto y el cliente está al día: se abre otro.")
                    start_game()

                panel.check_up_to_date(on_checked)
                return
            play_requested["value"] = True
            panel.verify(on_play_verified)

        def on_play_verified(result):
            play_requested["value"] = False
            if result in (RESULT_OK, RESULT_GAME_RUNNING):
                start_game()
            elif result == RESULT_OFFLINE:
                # Sin servidor de archivos se juega con lo que hay (puede andar el juego igual)
                logger.warning("No se pudo verificar el cliente (sin conexión): se abre igual.")
                start_game()
            elif result == RESULT_LAUNCHER_UPDATE:
                pass  # se reinicia: el launcher nuevo verifica y abre el juego
            elif messagebox.askyesno(PROJECT_NAME, get_txt("play_anyway"), parent=root):
                start_game()

        def start_game():
            launched = launch_game(
                # server_var.get(),
                "Online",
                state.window_mode.get(),
                state.resolution.get(),
                state.audio.get(),
                state.music.get(),
                state.volume.get(),
                state.lang.get(),
                btn_play,
                root
            )
            # Como Steam/Battle.net: con el juego abierto, el launcher se va a la bandeja
            if launched and state.close_action.get() == CLOSE_TO_TRAY:
                root.after(1000, hide_to_tray)

        btn_play.configure(command=play)
        btn_play.place(x=0, y=0)

        # --- BOTÓN CONFIG (Lado Derecho) ---
        # Pegado a Jugar: esquinas redondas solo a la derecha y una línea fina que
        # los separa, como un botón partido
        btn_cfg = IconButton(
            btn_container,
            glyph=SETTINGS_GLYPH,
            command=lambda: Options(state, root, on_repair=lambda: update_panel["panel"].repair()),
            width=40,
            height=40,
            fg_color=primary_color,
            hover_color=primary_color_light,
            bg="black",
            divider_color=primary_color_dark,
        )
        btn_cfg.grid(row=0, column=1)

        # -------- FRAMES -----------------------------
        # Resolución, audio e idioma están en Options: acá van las noticias
        frame_news = Frame(root, bg=bg_color)
        frame_status = Frame(root, bg=bg_color)
        frame_update = Frame(root, bg=bg_color)

        frame_news.pack(fill="x", pady=(0, 22))
        frame_status.pack(fill="x", pady=(0, 18))

        load_frame_news(frame_news, state)
        # Estado del servidor y próximos eventos (donde estaba el selector de servidor)
        load_frame_status(frame_status, state)

        # -------- SELECTOR DE SERVIDOR (desactivado) --------
        # Bajaba el ServerInfo.sse del servidor elegido. Con un solo servidor no
        # hace falta: el ServerInfo.sse va en el manifest como cualquier archivo.
        # frame_server = Frame(root, bg=bg_color)
        # frame_server.pack(fill="x", pady=(0, 6))
        # load_frame_server(frame_server, state, btn_play)

        # Jugar / Reparar: primero el launcher. Corre en el hilo de la verificación.
        def update_launcher_before_verify(progress_cb):
            if launcher_update["applying"] or game_running():
                return False
            info = check_and_update_launcher(progress_cb)
            if not info or not info.get("_new_launcher_path"):
                return False  # ya está al día (o falló): se sigue con los archivos
            # El launcher nuevo, al abrir, sigue solo con la verificación del cliente
            # (y abre el juego si esto empezó con Jugar)
            request_verify_after_update(then_play=play_requested["value"])
            launcher_update["applying"] = True
            ui.post(finish_launcher_update, info)
            return True

        after_update = consume_verify_after_update()
        update_panel["panel"] = load_frame_update(
            frame_update, state, btn_play,
            on_client_update=lambda: notify_if_hidden(get_txt("client_update_notify")),
            before_verify=update_launcher_before_verify,
            auto_verify=bool(after_update),
            on_auto_verify_done=on_play_verified if after_update == AFTER_UPDATE_PLAY else None)

        #Aqc'a cargo el btn a la GUI
        btn_container.pack()
        # Debajo de Jugar: una línea con el detalle de la verificación o el error
        frame_update.pack(fill="x")

        # Enlace
        label = Label(root, text=TEXTS[state.lang.get()]["register"], fg="dodger blue", cursor="hand2", font=("Arial", 10))
        label.config(bg=bg_color, pady=6)
        label.pack(pady=(2, 0))
        label.bind(
            "<Button-1>",
            lambda event: abrir_enlace(event, register_url or REGISTER_URL)
        )

        version = Label(root, text=f"{TEXTS.get(state.lang.get(), TEXTS['Spn'])['version']}: {VERSION}", fg="white", font=("Courier New", 8))
        version.config(bg=bg_color, fg="#adadad", pady=2)
        # Pegada al borde inferior de la ventana
        version.pack(side="bottom", pady=(0, 4))

        # -------- NUEVA VERSIÓN DEL LAUNCHER ----------
        # Al iniciar ya se actualiza solo. Si sale una versión con el launcher abierto,
        # no se reinicia por su cuenta (podría estar jugando): la versión pasa a ser
        # un enlace "Actualizar a X" y, si está en la bandeja, se avisa con una notificación.
        launcher_update = {"version": None, "notified": None, "applying": False, "prepared": None}

        def refresh_version_label(*args):
            txts = TEXTS.get(state.lang.get(), TEXTS["Spn"])
            text = f"{txts.get('version', 'Versión')}: {VERSION}"
            if launcher_update["applying"]:
                version.config(text=txts.get("launcher_updating", "Actualizando launcher..."),
                               fg="#adadad", cursor="")
            elif launcher_update["version"]:
                version.config(text=f"{text}  ·  {txts.get('launcher_update_link', 'Actualizar a')} "
                                    f"{launcher_update['version']}",
                               fg="dodger blue", cursor="hand2")
            else:
                version.config(text=text, fg="#adadad", cursor="")

        def on_launcher_info(info):
            if not info:
                return  # sin conexión: se reintenta en el próximo chequeo
            new_version = str(info.get("version") or "") if info.get("needUpdate") else None
            if new_version != launcher_update["version"]:
                launcher_update["version"] = new_version
                refresh_version_label()
            if new_version and launcher_update["prepared"] != new_version:
                # Se baja en silencio: al aplicarla el reemplazo es inmediato
                launcher_update["prepared"] = new_version
                threading.Thread(target=prepare_launcher_update, args=(info,), daemon=True,
                                 name="launcher-prefetch").start()
            if new_version and launcher_update["notified"] != new_version:
                launcher_update["notified"] = new_version
                logger.info(f"Nueva versión del launcher disponible: {new_version}")
                notify_if_hidden(get_txt("launcher_update_notify").format(version=new_version))

        def apply_launcher_update(event=None):
            if not launcher_update["version"] or launcher_update["applying"]:
                return
            # El juego depende del mutex del launcher: no se reemplaza con el juego abierto
            if game_running():
                messagebox.showinfo(PROJECT_NAME, get_txt("close_game_first"), parent=root)
                return
            launcher_update["applying"] = True
            refresh_version_label()

            def worker():
                info = check_and_update_launcher()
                ui.post(finish_launcher_update, info)

            threading.Thread(target=worker, daemon=True, name="launcher-update").start()

        def finish_launcher_update(info):
            new_path = info.get("_new_launcher_path") if info else None
            if not new_path:
                launcher_update["applying"] = False
                refresh_version_label()
                messagebox.showerror(PROJECT_NAME, get_txt("launcher_update_error"), parent=root)
                return
            tray.stop()
            # Lanza el updater y termina este proceso (sys.exit sale del mainloop)
            trigger_launcher_update(
                Path(new_path),
                Path(info["_current_exe"]),
                Path(info["_updater_path"]) if info.get("_updater_path") else None,
            )

        version.bind("<Button-1>", apply_launcher_update)

        def update_app_texts(*args):
            lang = state.lang.get()
            txts = TEXTS.get(lang, TEXTS["Spn"])
            panel = update_panel["panel"]
            if panel is not None and not panel.busy:
                btn_play.configure(text=panel.idle_text())
            label.config(text=txts.get("register", "Registrarse"))
            refresh_version_label()

        state.lang.trace_add("write", update_app_texts)

        # -------- BANDEJA DEL SISTEMA ----------------
        def get_txt(key, fallback=""):
            return TEXTS.get(state.lang.get(), TEXTS["Spn"]).get(key, fallback)

        tray = TrayIcon(root, PROJECT_NAME, state.lang.get(), on_play=lambda: btn_play.invoke())
        # El menú de la bandeja corre en otro hilo: recibe el idioma como texto, no el StringVar
        state.lang.trace_add("write", lambda *args: tray.set_lang(state.lang.get()))

        def hide_to_tray():
            tray.hide()
            if tray.available and not tray_hint_shown():
                tray.notify(get_txt("tray_hint"), PROJECT_NAME)
                set_tray_hint_shown()

        def notify_if_hidden(message):
            # Con la ventana visible alcanza con el aviso en pantalla
            if tray.available and root.state() in ("withdrawn", "iconic"):
                tray.notify(message, PROJECT_NAME)

        run_periodically(root, UPDATE_CHECK_MS, fetch_launcher_info, on_launcher_info,
                         name="launcher-update-check")

        def on_close():
            if state.close_action.get() == CLOSE_TO_TRAY and tray.available:
                hide_to_tray()
            else:
                tray.quit()

        root.protocol("WM_DELETE_WINDOW", on_close)
        # Si se abre launcher.exe otra vez, esta instancia muestra su ventana
        listen_for_show_requests(lambda: tray.post(tray.show))

        pywinstyles.change_header_color(root, "#000000")
        try:
            root.mainloop()
        finally:
            tray.stop()

