import hashlib
import os
import threading
import time
import urllib.parse

import requests
from customtkinter import CTkLabel

from const.colors import *
from const.config import MU_SERVER_URL, API_KEY, components_width, UPDATE_CHECK_MS
from const.paths import hash_cache_file
from const.texts import TEXTS
from utils.state import AppState
from utils.logger import logger
from utils.periodic import run_periodically
from services.client_files import (HashCache, ManifestItemError, UnsafePathError, client_matches,
                                   download_session, download_verified, game_running,
                                   needs_download, remove_deleted)
from utils.launcher_settings import get_verified_manifest_hash, set_verified_manifest_hash

CLIENT_URL = f"{MU_SERVER_URL}/downloads/Mu99bClassic/Client/"
MANIFEST_URL = f"{MU_SERVER_URL}/downloads/Mu99bClassic/manifest.json"
PENDING_COLOR = "#ffa500"
DETAIL_COLOR = "#adadad"
# (conexión, lectura): si el servidor no contesta se reintenta antes
TIMEOUT = (10, 60)
# La barra y el texto se refrescan como mucho cada tanto (no por cada parte bajada)
PROGRESS_REFRESH_S = 0.1

# Cómo terminó una verificación (lo recibe on_done)
RESULT_OK = "ok"                            # cliente igual al publicado
RESULT_OFFLINE = "offline"                  # no se pudo hablar con el servidor de archivos
RESULT_INCOMPLETE = "incomplete"            # algún archivo no se pudo actualizar
RESULT_GAME_RUNNING = "game_running"        # con el juego abierto no se pueden reemplazar archivos
RESULT_LAUNCHER_UPDATE = "launcher_update"  # el launcher se reinicia para actualizarse
RESULT_ERROR = "error"                      # otro error


def format_mb(n_bytes):
    return f"{n_bytes / (1024 * 1024):.1f} MB"


class VerifyRuns:
    """Una verificación a la vez. Un Reparar pedido mientras corre otra no se
    pierde: queda en espera y arranca cuando esa termina (si no, la otra diría
    "¡Cliente actualizado!" sin haber reparado)."""

    def __init__(self):
        self.busy = False
        self.repair_next = False

    def request(self, repair=False):
        """True si hay que arrancar ya; si está ocupado y es Reparar, queda en espera."""
        if self.busy:
            self.repair_next = self.repair_next or repair
            return False
        self.busy = True
        return True

    def finish(self):
        """Terminó la que corría. True si hay un Reparar en espera (ya marcado como
        en curso: hay que arrancarlo)."""
        if self.repair_next:
            self.repair_next = False
            return True
        self.busy = False
        return False


class UpdatePanel:
    """Lo que el resto del launcher puede pedirle al panel de actualización."""

    def __init__(self, start, is_busy, check, idle_text):
        self._start = start
        self._is_busy = is_busy
        self._check = check
        self._idle_text = idle_text

    def check_up_to_date(self, on_done):
        """Sin bajar nada: on_done(True) si el cliente es igual al publicado,
        False si hay archivos distintos, None si no se pudo consultar el servidor.
        Se llama en el hilo de tk."""
        self._check(on_done)

    def verify(self, on_done=None, launcher_first=True):
        """Verifica y actualiza el cliente; al terminar llama on_done(resultado) en
        el hilo de tk. Si ya hay una verificación en curso, espera a esa."""
        self._start(on_done, launcher_first)

    def repair(self):
        """Reparar cliente: verifica leyendo todos los archivos (sin la caché)."""
        # Sin buscar launcher nuevo: si se actualizara, el launcher nuevo haría una
        # verificación normal y diría "actualizado" sin haber reparado
        self._start(None, False, repair=True)

    def idle_text(self):
        """Texto de Jugar en reposo: "JUGAR" o "ACTUALIZAR Y JUGAR" si hay algo pendiente."""
        return self._idle_text()

    @property
    def busy(self):
        return self._is_busy()


def load_frame_update(frame1, state: AppState, btn_play, on_client_update=None,
                      before_verify=None, auto_verify=False, on_auto_verify_done=None):
    """
    El progreso se ve en btn_play (un PlayButton: se llena y dice "DESCARGANDO 34%");
    en frame1 queda una sola línea chica con el detalle o el error.
    on_client_update(): se llama una vez por cada manifest nuevo detectado
    mientras el launcher está abierto (para avisar desde la bandeja).
    before_verify(progress_cb): corre en el hilo de la verificación antes de bajar
    archivos. Si devuelve True, el launcher se está actualizando y se reinicia:
    no se sigue con los archivos (los verifica el launcher nuevo).
    auto_verify: arrancar la verificación sola al abrir; al terminar se llama
    on_auto_verify_done(resultado).
    Devuelve un UpdatePanel.
    """
    # busy: hay una verificación en curso. pending: hay archivos distintos a los
    # publicados. notified: hash ya avisado. outdated: manifest con el que ya se
    # comparó y el cliente estaba desactualizado. waiting: on_done pendientes.
    runs = VerifyRuns()
    status = {"pending": False, "notified": None, "outdated": None, "waiting": [],
              "phase": ""}
    cache = HashCache(str(hash_cache_file()))

    def get_txt(key, default=""):
        lang = state.lang.get()
        return TEXTS.get(lang, TEXTS.get("Spn", {})).get(key, default)

    # Una línea: detalle mientras trabaja ("12.0 / 349.0 MB") o el último error
    label_detail = CTkLabel(frame1, text="", height=16, font=("Arial", 11),
                            text_color=DETAIL_COLOR, wraplength=components_width)
    label_detail.pack(pady=(4, 0))

    def idle_text():
        if status["pending"]:
            return get_txt("play_update", "ACTUALIZAR Y JUGAR")
        return get_txt("play", "JUGAR")

    def show_idle():
        if not runs.busy:
            btn_play.configure(text=idle_text())

    def set_phase(key, fallback):
        """Lo que dice Jugar mientras trabaja ("VERIFICANDO 0%")."""
        status["phase"] = get_txt(key, fallback)
        update_ui_status(None, 0)

    def update_ui_status(text, progress=None, error=False):
        """text: detalle (None = no tocarlo). progress: 0..1 en el botón (None = no tocarlo).
        Se puede llamar desde cualquier hilo."""
        def _update():
            if text is not None:
                label_detail.configure(text=text, text_color=PENDING_COLOR if error else DETAIL_COLOR)
            if progress is not None:
                btn_play.set_progress(progress)
                btn_play.configure(text=f"{status['phase']} {int(progress * 100)}%")
        frame1.after(0, _update)

    def show_error(text):
        update_ui_status(text, error=True)

    def iniciar_update(on_done=None, launcher_first=True, repair=False):
        """repair: leer todos los archivos sin confiar en la caché de hashes
        (Reparar cliente). Si ya hay una verificación en curso, se espera a esa."""
        if on_done:
            status["waiting"].append(on_done)
        if runs.request(repair):
            start_thread(launcher_first, repair)

    def start_thread(launcher_first, repair):
        threading.Thread(target=proceso_verificacion, args=(launcher_first, repair),
                         daemon=True, name="client-verify").start()

    def download_all(session, to_download):
        """Baja la lista con progreso por bytes. Devuelve las rutas que fallaron."""
        total_bytes = sum(item.get("size") or 0 for item in to_download) or 1
        done = {"bytes": 0, "shown": 0.0}
        fallidos = []
        n = len(to_download)
        for i, item in enumerate(to_download):
            path_norm = os.path.normpath(item["path"])

            def show(force=False, i=i, path_norm=path_norm):
                now = time.monotonic()
                if not force and now - done["shown"] < PROGRESS_REFRESH_S:
                    return
                done["shown"] = now
                update_ui_status(f"{format_mb(done['bytes'])} / {format_mb(total_bytes)}",
                                 min(done["bytes"] / total_bytes, 1.0))

            def on_bytes(k):
                done["bytes"] += k
                show()

            show(force=True)
            start_bytes = done["bytes"]
            file_url = CLIENT_URL + urllib.parse.quote(item["path"].replace("\\", "/"))
            try:
                if not download_verified(session, file_url, item, on_bytes=on_bytes,
                                         timeout=TIMEOUT, cache=cache):
                    # Listado en el manifest pero ausente en el servidor:
                    # se sigue con el resto y al final se informa el error.
                    logger.warning(f"No existe en el servidor (404): {file_url}")
                    fallidos.append(item["path"])
            except ManifestItemError:
                logger.warning(f"Lo descargado no coincide con el manifest: {file_url}")
                fallidos.append(item["path"])
            # Que la barra no cuente de más (archivo fallido) ni de menos (tamaño mal informado)
            done["bytes"] = start_bytes + (item.get("size") or 0)
        return fallidos

    def proceso_verificacion(launcher_first, repair=False):
        frame1.after(0, lambda: btn_play.configure(state="disabled"))
        if repair:
            set_phase("repairing_btn", "REPARANDO")
        else:
            set_phase("verifying_btn", "VERIFICANDO")
        update_ui_status("")
        result = RESULT_ERROR
        session = download_session(API_KEY)
        try:
            if game_running():
                show_error(get_txt("close_game_to_update", "Cerrá el juego para actualizar el cliente."))
                result = RESULT_GAME_RUNNING
                return
            # Primero el launcher: si hay versión nueva se instala y el nuevo sigue con los archivos
            if before_verify and launcher_first:
                update_ui_status(get_txt("checking_launcher", "Buscando versión nueva del launcher..."))
                if before_verify(update_ui_status):
                    result = RESULT_LAUNCHER_UPDATE
                    return

            update_ui_status(get_txt("connecting_server", "Conectando con el servidor..."))
            r = session.get(MANIFEST_URL, timeout=TIMEOUT)
            r.raise_for_status()
            remote_manifest = r.json()
            manifest_hash = hashlib.sha256(r.content).hexdigest()
            archivos = remote_manifest.get("files", [])
            total = len(archivos)

            # 1. Comparar (con la caché casi no se leen archivos; al reparar se leen todos)
            if repair:
                logger.info("Reparar cliente: se recalcula el sha256 de todos los archivos.")
            to_download = []
            fallidos = []
            last = 0.0
            for i, item in enumerate(archivos):
                now = time.monotonic()
                if now - last >= PROGRESS_REFRESH_S:
                    last = now
                    update_ui_status(os.path.normpath(item["path"]), i / total)
                try:
                    if needs_download(item, cache=cache, force=repair):
                        to_download.append(item)
                except UnsafePathError:
                    logger.error(f"Ruta inválida en el manifest: {item.get('path')!r}")
                    fallidos.append(item.get("path"))
            cache.save()

            # 2. Bajar lo distinto
            if to_download:
                logger.info(f"Archivos a actualizar: {len(to_download)}")
                set_phase("downloading_btn", "DESCARGANDO")
                fallidos += download_all(session, to_download)
                cache.save()

            # 3. Borrar lo que se sacó del cliente publicado
            removed, not_removed = remove_deleted(remote_manifest, cache=cache)
            if removed:
                logger.info(f"Archivos obsoletos borrados: {removed}")
                cache.save()
            if not_removed:
                logger.warning(f"No se pudieron borrar archivos obsoletos: {not_removed}")

            if fallidos:
                # No se marca como verificado: el cliente NO quedó al día.
                logger.error(f"Actualización incompleta, {len(fallidos)} archivo(s): {fallidos}")
                show_error(get_txt("client_update_incomplete", "Error: {n} archivo(s) sin actualizar")
                           .format(n=len(fallidos)))
                result = RESULT_INCOMPLETE
                return

            update_ui_status(get_txt("client_updated", "¡Cliente actualizado! Ya podés jugar."), 1.0)
            set_verified_manifest_hash(manifest_hash)
            result = RESULT_OK
        except PermissionError as e:
            # Windows no deja reemplazar un archivo en uso (por ejemplo Main.dll con el juego abierto)
            logger.error(f"Archivo en uso durante la actualización: {e}")
            show_error(get_txt("close_game_to_update", "Cerrá el juego para actualizar el cliente."))
            result = RESULT_GAME_RUNNING
        except requests.exceptions.RequestException as e:
            logger.error(f"Error de red durante la actualización: {e}", exc_info=True)
            show_error(get_txt("connection_error", "Error de conexión con el servidor"))
            result = RESULT_OFFLINE
        except Exception as e:
            logger.error(f"Error durante la actualización: {e}", exc_info=True)
            show_error(f"{get_txt('error', 'Error')}: {e}")
            result = RESULT_ERROR
        finally:
            session.close()
            cache.save()
            try:
                frame1.after(0, finish_verification, result)
            except Exception:
                pass  # la ventana se cerró

    def finish_verification(result):
        if result == RESULT_OK:
            status["pending"] = False
        if runs.finish():
            if result != RESULT_LAUNCHER_UPDATE:
                # Reparar pedido mientras corría esta: va ahora. Los que esperaban
                # (por ejemplo Jugar) esperan también a la reparación.
                start_thread(False, True)
                return
            runs.busy = False  # el launcher se reinicia: no se repara ahora
        if result != RESULT_LAUNCHER_UPDATE:
            # Si el launcher se está por reiniciar, Jugar queda bloqueado
            btn_play.set_progress(None)
            btn_play.configure(state="normal", text=idle_text())
        callbacks, status["waiting"] = status["waiting"], []
        for cb in callbacks:
            try:
                cb(result)
            except Exception as e:
                logger.error(f"Error al terminar la verificación: {e}", exc_info=True)

    state.lang.trace_add("write", lambda *args: show_idle())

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
        try:
            return remote_hash, client_matches(r.json(), cache=cache)
        finally:
            cache.save()

    def on_client_checked(result):
        if not result or runs.busy:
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
            show_idle()
        if pending and status["notified"] != remote_hash:
            status["notified"] = remote_hash
            logger.info("Hay una actualización del cliente (archivos distintos a los publicados)")
            if on_client_update:
                on_client_update()

    run_periodically(frame1, UPDATE_CHECK_MS, check_client, on_client_checked,
                     first_delay_ms=3000, name="client-update-check")

    def check_now(on_done):
        """Mismo chequeo que el periódico, a pedido (por ejemplo antes de abrir
        otra ventana del juego). También actualiza el aviso de "hay actualización"."""
        def worker():
            try:
                result = check_client()
            except Exception as e:
                logger.warning(f"No se pudo consultar si el cliente está al día: {e}")
                result = None

            def done():
                on_client_checked(result)
                if result is None:
                    on_done(None)
                else:
                    remote_hash, up_to_date = result
                    on_done(up_to_date or remote_hash == get_verified_manifest_hash())
            try:
                frame1.after(0, done)
            except Exception:
                pass  # la ventana se cerró
        threading.Thread(target=worker, daemon=True, name="client-check-now").start()

    if auto_verify:
        logger.info("Launcher actualizado desde Reparar/Jugar: se sigue con la verificación del cliente.")
        frame1.after(800, lambda: iniciar_update(on_auto_verify_done, launcher_first=False))

    return UpdatePanel(iniciar_update, lambda: runs.busy, check_now, idle_text)
