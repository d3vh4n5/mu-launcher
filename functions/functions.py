import time
from tkinter import ttk, messagebox
import shutil
import subprocess
import winreg
import webbrowser
import ctypes

from const.config import *
from const.texts import TEXTS
from utils.logger import logger

# =========================
# FUNCIONES
# =========================

# Handle del mutex que Main.dll busca al iniciar (CheckLauncher).
# Se guarda a nivel módulo para que no se libere mientras el launcher esté abierto.
_launcher_mutex = None

def ensure_launcher_mutex():
    global _launcher_mutex
    if _launcher_mutex:
        return
    _launcher_mutex = ctypes.windll.kernel32.CreateMutexW(None, False, LAUNCHER_MUTEX)
    if not _launcher_mutex:
        raise OSError(f"No se pudo crear el mutex del launcher (error {ctypes.GetLastError()})")

def get_registry_value(clave):
    route = r"Software\Webzen\MU\config"
    try:
        reg = winreg.ConnectRegistry(None, winreg.HKEY_CURRENT_USER)
        key = winreg.OpenKey(reg, route)
        valor, tipo = winreg.QueryValueEx(key, clave)
        winreg.CloseKey(key)
        return valor
    except (FileNotFoundError, OSError):
        return False

def set_reg_dword(var_name, var_value, reg_type = "REG_DWORD"):
    try:
        key = winreg.CreateKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Webzen\MU\config"
        )

        winreg.SetValueEx(
            key,
            var_name,
            0,
            winreg.REG_DWORD 
                if reg_type == "REG_DWORD" 
                else winreg.REG_SZ,
            var_value
        )
    except Exception as e:
        logger.error(f"No se pudo escribir en el registro para {var_name}: {e}", exc_info=True)
        messagebox.showerror(
            "Error",
            f"No se pudo escribir en el registro\n{e}"
        )


def launch_game(server, windowed, resolution, audio, music, volume, lang, btn_play, root):
    """Devuelve True si main.exe se lanzó."""
    txt_launching = TEXTS.get(lang, TEXTS["Spn"]).get("launching", "Lanzando...")
    btn_play.configure(state="disabled", text=txt_launching) # Evitar múltiples clicks
    root.update()
    
    # Ejecutar MU
    try:
        logger.info(f"Lanzando el juego con configuración: Windowed={windowed}, Res={resolution}, Audio={audio}, Music={music}")
        set_reg_dword("WindowMode", windowed)
        resolution_number = RESOLUTION_MAP[resolution]
        set_reg_dword("Resolution", resolution_number)
        set_reg_dword("SoundOnOff", audio)
        set_reg_dword("MusicOnOff", music)
        set_reg_dword("VolumeLevel", volume)
        set_reg_dword("LangSelection", lang, "REG_SZ")

        # Validaciones
        if not MAIN_EXE.exists():
            logger.error(f"No se encontró main.exe en: {MU_PATH}")
            messagebox.showerror(
                "Error",
                f"No se encontró main.exe en:\n{MU_PATH}"
            )
            return False
        ensure_launcher_mutex()
        subprocess.Popen(str(MAIN_EXE), cwd=str(MU_PATH))
        logger.info("Juego iniciado correctamente (main.exe lanzado).")
        return True

    except Exception as e:
        logger.error(f"No se pudo ejecutar el juego: {e}", exc_info=True)
        messagebox.showerror("Error", f"No se pudo ejecutar el juego\n{e}")

        return False
    finally:
        def restore_play_button():
            # Si mientras tanto empezó una verificación, el botón lo maneja ella
            if btn_play.cget("text") == txt_launching:
                txt_play = TEXTS.get(lang, TEXTS["Spn"]).get("play", "JUGAR")
                btn_play.configure(state="normal", text=f"{txt_play}     ")
        root.after(2000, restore_play_button)

def abrir_enlace(event, register_url=None):
    url = register_url or REGISTER_URL
    webbrowser.open(url)