from tkinter import Label, Frame
import tkinter
import customtkinter as ctk
from components.frame_lang import load_frame_lang
from components.frame_window import load_frame_window
from components.frame_audio import load_frame_audio
from components.frame_close import load_frame_close
from components.frame_account import load_frame_account
import pywinstyles
from utils.window_icon import set_window_icon
from utils.state import AppState
from utils.styles import style
from const.colors import bg_color, primary_color, primary_color_light
from const.config import app_width, components_width

from const.texts import TEXTS

OPTIONS_HEIGHT = 760


class Options(ctk.CTkToplevel):
    def __init__(self, app_state: AppState, parent=None, on_repair=None):
        """on_repair(): se llama al tocar Reparar cliente (después de guardar y cerrar)."""
        super().__init__(parent)
        self.app_state = app_state
        self.on_repair = on_repair

        def get_txt(key, fallback=""):
            lang = self.app_state.lang.get()
            return TEXTS.get(lang, TEXTS.get("Spn", {})).get(key, fallback)

        txt_options = get_txt("options_title", "Opciones")
        self.title(txt_options)
        x = self.winfo_screenmmwidth() *  2
        # Centrada en vertical: con todas las opciones es más alta que antes
        y = max(10, (self.winfo_screenheight() - OPTIONS_HEIGHT) // 2 - 20)
        self.geometry(f"{app_width}x{OPTIONS_HEIGHT}+{x}+{y}")
        self.resizable(False, False)
        self.configure(fg_color=bg_color)
        self.attributes("-alpha", 0.95)

        if parent:
            self.transient(parent)
            self.grab_set()

        # CTkToplevel pone su ícono propio a los 200 ms: aplicamos el nuestro después
        set_window_icon(self, delay_ms=250)

        style(self)

        # Titulo
        self.lbl_title = Label(
            self,
            text=txt_options,
            font=("Arial", 14, "bold"),
            bg=bg_color,
            fg="white",
        )
        self.lbl_title.pack(pady=10)

        # -------- FRAMES -----------------------------
        frame_window = Frame(self, width=app_width, bg=bg_color)
        frame_account = Frame(self, width=app_width, bg=bg_color)
        frame_audio = Frame(self, width=app_width, bg="#0A0A0A", pady=10)
        frame_idioma = Frame(self, bg=bg_color)
        frame_close = Frame(self, bg=bg_color)

        for frame in [frame_window, frame_account, frame_audio, frame_idioma, frame_close]:
            frame.pack(fill="x", pady=6)

        load_frame_window(frame_window, app_state)
        load_frame_account(frame_account, app_state)
        load_frame_audio(frame_audio, app_state)
        load_frame_lang(frame_idioma, app_state)
        load_frame_close(frame_close, app_state)

        self.btn_save = ctk.CTkButton(
            self,
            text=get_txt("save", "Guardar"),
            width=components_width,
            anchor=tkinter.CENTER,
            fg_color=primary_color,
            command=self.save_and_close
        )
        self.btn_save.pack(pady=(10, 6))

        # Reparar cliente: secundario. Lee todos los archivos sin la caché, para
        # cuando algo se rompió sin cambiar tamaño ni fecha. El progreso se ve en Jugar.
        self.btn_repair = None
        self.lbl_repair = None
        if on_repair:
            self.btn_repair = ctk.CTkButton(
                self,
                text=get_txt("repair_btn", "Reparar cliente"),
                width=160,
                height=28,
                corner_radius=8,
                font=("Segoe UI", 12),
                fg_color="transparent",
                hover_color=primary_color,
                border_width=1,
                border_color=primary_color_light,
                text_color="#d8ccef",
                cursor="hand2",
                command=self.repair,
            )
            self.btn_repair.pack(pady=(4, 2))
            self.lbl_repair = Label(
                self,
                text=get_txt("repair_hint"),
                bg=bg_color,
                fg="#8c8c8c",
                font=("Arial", 8),
                wraplength=components_width,
                justify="center",
            )
            self.lbl_repair.pack()

        def update_options_lang(*args):
            t_opt = get_txt("options_title", "Opciones")
            t_save = get_txt("save", "Guardar")
            self.title(t_opt)
            self.lbl_title.config(text=t_opt)
            self.btn_save.configure(text=t_save)
            if self.btn_repair:
                self.btn_repair.configure(text=get_txt("repair_btn", "Reparar cliente"))
                self.lbl_repair.config(text=get_txt("repair_hint"))

        self.app_state.lang.trace_add("write", update_options_lang)

        try:
            pywinstyles.change_header_color(self, "#000000")
        except Exception:
            pass

    def save_and_close(self):
        self.app_state.save_all()
        self.destroy()

    def repair(self):
        self.save_and_close()
        self.on_repair()


