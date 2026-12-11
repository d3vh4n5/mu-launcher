import hashlib
from tkinter import StringVar, Label
from customtkinter import CTkComboBox, CTkProgressBar, CTkButton, CTkLabel
from const.colors import *
from const.config import MU_SERVER_URL, API_KEY, components_width, UPDATE_CHECK_MS
from const.texts import TEXTS
from utils.state import AppState
from utils.logger import logger
from utils.periodic import run_periodically
from services.client_files import ManifestItemError, client_matches, needs_download, save_verified
from utils.launcher_settings import get_verified_manifest_hash, set_verified_manifest_hash
import threading
import requests
import os
import urllib.parse

CLIENT_URL = f"{MU_SERVER_URL}/downloads/Mu99bClassic/Client/"
MANIFEST_URL = f"{MU_SERVER_URL}/downloads/Mu99bClassic/manifest.json"
PENDING_COLOR = "#ffa500"


def load_frame_update(frame1, state: AppState, btn_play, on_client_update=None):
    """
    on_client_update(): se llama una vez por cada manifest nuevo detectado
    mientras el launcher está abierto (para avisar desde la bandeja).
    """
    # busy: hay una verificación en curso. pending: hay archivos distintos a los
    # publicados. notified: hash ya avisado. outdated: manifest con el que ya se
    # comparó y el cliente estaba desactualizado.
    status = {"busy": False, "pending": False, "notified": None, "outdated": None}

    def get_txt(key, default=""):
        lang = state.lang.get()
        return TEXTS.get(lang, TEXTS.get("Spn", {})).get(key, default)

    # 1. Definimos la etiqueta y la variable
    label_status = CTkLabel(
        frame1,
        text=get_txt("status_ready", "Estado: Listo")
    )
    label_status.pack()
    default_text_color = label_status.cget("text_color")

    def show_idle_status():
        if status["pending"]:
            label_status.configure(text=get_txt("client_update_available", "Hay una actualización del cliente"),
                                   text_color=PENDING_COLOR)
        else:
            label_status.configure(text=get_txt("status_ready", "Estado: Listo"),
                                   text_color=default_text_color)

    # Barra de progreso
    progress_bar = CTkProgressBar(
        frame1, 
        width=components_width, 
        progress_color=primary_color,
        mode="determinate"
    )
    progress_bar.set(0)
    progress_bar.pack(pady=10)

    def update_ui_status(text, progress=None):
        def _update():
            label_status.configure(text=text, text_color=default_text_color)
            if progress is not None:
                progress_bar.set(progress)
        frame1.after(0, _update)

    def iniciar_update():
        if status["busy"]:
            return
        status["busy"] = True
        thread = threading.Thread(target=proceso_verificacion)
        thread.daemon = True
        thread.start()

    def proceso_verificacion():
        frame1.after(0, lambda: btn_play.configure(state="disabled"))
        txt_verifying = get_txt("verifying", "Verificando...")
        frame1.after(0, lambda: btn_update.configure(state="disabled", text=txt_verifying))

        headers = {
            "x-api-key": API_KEY
        }

        verified = False
        try:
            update_ui_status(get_txt("connecting_server", "Conectando con el servidor..."), 0)
            r = requests.get(MANIFEST_URL, headers=headers, timeout=15)
            r.raise_for_status()
            remote_manifest = r.json()
            manifest_hash = hashlib.sha256(r.content).hexdigest()

            archivos = remote_manifest.get("files", [])
            total = remote_manifest.get("file_count", len(archivos))

            if total == 0:
                update_ui_status(get_txt("client_updated", "¡Cliente actualizado! Ya podés jugar."), 1.0)
                set_verified_manifest_hash(manifest_hash)
                verified = True
                return

            txt_verifying_label = get_txt("verifying", "Verificando")
            txt_downloading_label = get_txt("downloading", "Descargando")
            fallidos = []

            for i, item in enumerate(archivos):
                path_local = item["path"]
                path_local_norm = os.path.normpath(path_local)
                progress_val = i / total
                update_ui_status(f"{txt_verifying_label} ({i+1}/{total}): {path_local_norm}", progress_val)

                # Descarga solo si falta o es distinto del publicado
                if needs_download(item):
                    update_ui_status(f"{txt_downloading_label} ({i+1}/{total}): {path_local_norm}", progress_val)

                    url_relativa = urllib.parse.quote(path_local.replace("\\", "/"))
                    file_url = CLIENT_URL + url_relativa

                    r_file = requests.get(file_url, headers=headers, timeout=30)
                    if r_file.status_code == 404:
                        # Archivo listado en el manifest pero ausente en el servidor:
                        # se sigue con el resto y al final se informa el error.
                        logger.warning(f"No existe en el servidor (404): {file_url}")
                        fallidos.append(path_local)
                        continue
                    r_file.raise_for_status()

                    try:
                        save_verified(item, r_file.content)
                    except ManifestItemError:
                        logger.warning(f"Lo descargado no coincide con el manifest: {file_url}")
                        fallidos.append(path_local)

            if fallidos:
                # No se marca como verificado: el cliente NO quedó al día.
                logger.error(f"Actualización incompleta, {len(fallidos)} archivo(s): {fallidos}")
                update_ui_status(get_txt("client_update_incomplete", "Error: {n} archivo(s) sin actualizar")
                                 .format(n=len(fallidos)), 0)
                return

            update_ui_status(get_txt("client_updated", "¡Cliente actualizado! Ya podés jugar."), 1.0)
            set_verified_manifest_hash(manifest_hash)
            verified = True

        except requests.exceptions.RequestException as e:
            logger.error(f"Error de red durante la actualización: {e}", exc_info=True)
            update_ui_status(get_txt("connection_error", "Error de conexión con el servidor"), 0)
        except Exception as e:
            logger.error(f"Error durante la actualización: {e}", exc_info=True)
            txt_err = get_txt("error", "Error")
            update_ui_status(f"{txt_err}: {e}", 0)
        finally:
            txt_btn_normal = get_txt("verify_update_btn", "Verificar y Actualizar Cliente ⬇️⏬")
            txt_play_normal = TEXTS.get(state.lang.get(), TEXTS.get("Spn", {})).get("play", "JUGAR")
            frame1.after(0, lambda: btn_play.configure(state="normal", text=f"{txt_play_normal}     "))
            frame1.after(0, lambda: btn_update.configure(state="normal", text=txt_btn_normal))
            frame1.after(0, finish_verification, verified)

    def finish_verification(verified):
        status["busy"] = False
        if verified:
            status["pending"] = False

    # Botón para iniciar la verificación/actualización
    btn_update = CTkButton(
        frame1,
        text=get_txt("verify_update_btn", "Verificar y Actualizar Cliente ⬇️⏬"),
        width=components_width,
        fg_color=primary_color,
        command=iniciar_update
    )
    btn_update.pack(pady=10)

    def update_language_texts(*args):
        btn_update.configure(text=get_txt("verify_update_btn", "Verificar y Actualizar Cliente ⬇️⏬"))
        if not status["busy"]:
            show_idle_status()

    state.lang.trace_add("write", update_language_texts)

    # -------- Chequeo periódico del manifest ----------------
    # Si el manifest no es el último verificado en esta PC, se comparan los
    # archivos: solo se avisa cuando alguno es realmente distinto.
    def check_client():
        r = requests.get(MANIFEST_URL, headers={"x-api-key": API_KEY}, timeout=15)
        r.raise_for_status()
        remote_hash = hashlib.sha256(r.content).hexdigest()
        if remote_hash == get_verified_manifest_hash():
            return remote_hash, True
        if remote_hash == status["outdated"]:
            return remote_hash, False  # ya comparado: no se relee todo cada vez
        return remote_hash, client_matches(r.json())

    def on_client_checked(result):
        if not result or status["busy"]:
            return
        remote_hash, up_to_date = result
        # El botón pudo terminar de actualizar mientras se comparaba
        if not up_to_date and remote_hash == get_verified_manifest_hash():
            up_to_date = True
        if up_to_date:
            set_verified_manifest_hash(remote_hash)
        else:
            status["outdated"] = remote_hash
        pending = not up_to_date
        if pending != status["pending"]:
            status["pending"] = pending
            show_idle_status()
        if pending and status["notified"] != remote_hash:
            status["notified"] = remote_hash
            logger.info("Hay una actualización del cliente (archivos distintos a los publicados)")
            if on_client_update:
                on_client_update()

    run_periodically(frame1, UPDATE_CHECK_MS, check_client, on_client_checked,
                     first_delay_ms=3000, name="client-update-check")

