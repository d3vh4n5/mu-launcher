from tkinter import Label

import customtkinter as ctk

from const.colors import primary_color, primary_color_light
from const.config import components_width
from const.texts import TEXTS
from utils.state import AppState

BITS = (16, 32)


def load_frame_account(frame, state: AppState):
    """Opciones del juego que tenía el launcher viejo: usuario guardado (main.exe lo
    completa al iniciar sesión) y colores (16 / 32 bits). Se guardan con Guardar."""
    def get_txt(key, fallback=""):
        return TEXTS.get(state.lang.get(), TEXTS["Spn"]).get(key, fallback)

    # Lo que haya guardado el juego desde que se abrió el launcher
    state.reload_game_account()

    lbl_user = Label(frame, text=get_txt("user_label", "Usuario"), bg="black", fg="white")
    lbl_user.pack()
    # Sin textvariable: con una variable ligada CTkEntry no muestra el placeholder
    entry_user = ctk.CTkEntry(
        frame,
        width=components_width,
        border_color=primary_color,
        placeholder_text=get_txt("user_placeholder", "Se completa al iniciar el juego"),
    )
    if state.user_id.get():
        entry_user.insert(0, state.user_id.get())
    entry_user.bind("<KeyRelease>", lambda e: state.user_id.set(entry_user.get()))
    entry_user.pack(pady=(4, 10))

    lbl_colors = Label(frame, text=get_txt("colors", "Colores"), bg="black", fg="white")
    lbl_colors.pack()

    def bits_text(bits):
        return get_txt(f"bits{bits}", f"{bits} bits")

    def on_bits(choice):
        for bits in BITS:
            if bits_text(bits) == choice:
                state.color_depth.set(bits)

    seg_colors = ctk.CTkSegmentedButton(
        frame,
        values=[bits_text(b) for b in BITS],
        width=components_width,
        dynamic_resizing=False,
        selected_color=primary_color,
        selected_hover_color=primary_color_light,
        command=on_bits,
    )
    seg_colors.set(bits_text(state.color_depth.get()))
    seg_colors.pack(pady=4)

    def update_texts(*args):
        lbl_user.config(text=get_txt("user_label", "Usuario"))
        lbl_colors.config(text=get_txt("colors", "Colores"))
        seg_colors.configure(values=[bits_text(b) for b in BITS])
        seg_colors.set(bits_text(state.color_depth.get()))

    state.lang.trace_add("write", update_texts)
