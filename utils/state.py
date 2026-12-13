from tkinter import BooleanVar, IntVar, StringVar

from const.config import RESOLUTION_MAP
from functions.functions import get_registry_value, set_reg_dword
from utils.launcher_settings import get_close_action, set_close_action

mapa_invertido = {v: k for k, v in RESOLUTION_MAP.items()}

class AppState:
    def __init__(self):
        self.can_launch = False
        self.window_mode= BooleanVar(value=get_registry_value("WindowMode") == 1)
        val_registro = get_registry_value("Resolution")
        self.resolution = StringVar(
            value=mapa_invertido.get(val_registro, "800 x 600")
        )
        self.audio = BooleanVar(value=get_registry_value("SoundOnOff") == 1)
        self.music = BooleanVar(value=get_registry_value("MusicOnOff") == 1)
        # get_registry_value devuelve False si no existe; 0 es un volumen válido
        # (con "or 5" el volumen 0 volvía a 5 al reabrir)
        vol = get_registry_value("VolumeLevel")
        self.volume = IntVar(value=vol if type(vol) is int and 0 <= vol <= 10 else 5)
        val_reg = get_registry_value("LangSelection")
        self.lang = StringVar(
            value=val_reg if val_reg in ["Spn", "Eng", "Por"] else "Eng"
        )
        # Usuario que main.exe completa al iniciar sesión, y colores (0 = 16 bits, 1 = 32 bits)
        self.user_id = StringVar()
        self.color_depth = IntVar()
        self.reload_game_account()
        # Qué hace la X de la ventana: "tray" (bandeja) o "exit" (cerrar)
        self.close_action = StringVar(value=get_close_action())

    def save_close_action(self):
        set_close_action(self.close_action.get())

    def set_lang(self, lang: StringVar):
        print('Setting lang; ', lang.get())
        self.lang = lang

    def save_window_mode(self):
        val = 1 if self.window_mode.get() else 0
        set_reg_dword("WindowMode", val)
        
    def save_resolution(self, choice=None):
        val = RESOLUTION_MAP.get(self.resolution.get(), 1)
        set_reg_dword("Resolution", val)
    
    def save_audio(self):
        val = 1 if self.audio.get() else 0
        set_reg_dword("SoundOnOff", val)
    
    def save_music(self):
        val = 1 if self.music.get() else 0
        set_reg_dword("MusicOnOff", val)
    
    def save_volume(self, val: int = None):
        if val is None:
            val = self.volume.get()
        set_reg_dword("VolumeLevel", int(val))

    def reload_game_account(self):
        """Relee usuario y colores del registro. Se llama al abrir Opciones: con el
        launcher abierto, main.exe puede haber guardado otro usuario, y Guardar
        escribiría el viejo."""
        user = get_registry_value("ID")
        self.user_id.set(user if isinstance(user, str) else "")
        # get_registry_value devuelve False si no existe (y False == 0): sin valor, 32 bits
        depth = get_registry_value("ColorDepth")
        self.color_depth.set(16 if type(depth) is int and depth == 0 else 32)

    def save_user_id(self):
        self.user_id.set(self.user_id.get().strip())
        set_reg_dword("ID", self.user_id.get(), "REG_SZ")

    def save_color_depth(self):
        set_reg_dword("ColorDepth", 0 if self.color_depth.get() == 16 else 1)

    def save_lang(self):
        set_reg_dword("LangSelection", self.lang.get(), "REG_SZ")
    
    def set_can_launch(self, value: bool):
        self.can_launch = value
    
    def save_all(self):
        print("Guardando configuración completa...")
        self.save_window_mode()
        self.save_resolution()
        self.save_audio()
        self.save_music()
        self.save_volume()
        self.save_lang()
        self.save_user_id()
        self.save_color_depth()
        self.save_close_action()