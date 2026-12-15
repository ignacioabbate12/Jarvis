"""
Ajustes de J.A.R.V.I.S.: panel de control estilo HUD.

    py ajustes.py      (o desde la orbe: clic derecho > Ajustes…)

Todo lo que cambies acá se guarda en el archivo .env.
"""

import datetime
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
from pathlib import Path
from tkinter import colorchooser

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageTk

CARPETA = Path(__file__).resolve().parent
ENV = CARPETA / ".env"
EJEMPLO = CARPETA / ".env.example"

# --- Estilo HUD ------------------------------------------------------------------
ANCHO, ALTO = 1000, 700
FONDO = "#03070c"
PANEL = "#060e17"
CAMPO = "#0a1520"
TEXTO = "#e2f7ff"
TENUE = "#5f7f94"
VERDE = "#46e0a0"
ROJO = "#ff6b6b"
AMBAR = "#ffc24a"

F_TITULO = ("Bahnschrift Light", 22)
F_SECCION = ("Bahnschrift SemiBold", 15)
F_ETIQUETA = ("Bahnschrift", 10)
F_NAV = ("Bahnschrift", 11)
F_DATO = ("Consolas", 10)
F_DATO_CHICO = ("Consolas", 8)
F_AYUDA = ("Segoe UI", 9)
F_NORMAL = ("Segoe UI", 10)

COLORES = [
    ("CIAN", "#50dcff"), ("REACTOR", "#8ff3ff"), ("AZUL", "#3d8bff"), ("VIOLETA", "#b07cff"),
    ("ROJO", "#ff4a3d"), ("DORADO", "#ffc24a"), ("VERDE", "#3dffa0"), ("BLANCO", "#e8f4ff"),
]
VOCES = [
    ("Jorge · México (hombre)", "es-MX-JorgeNeural"),
    ("Álvaro · España (hombre)", "es-ES-AlvaroNeural"),
    ("Tomás · Argentina (hombre)", "es-AR-TomasNeural"),
    ("Alonso · Neutro (hombre)", "es-US-AlonsoNeural"),
    ("Gonzalo · Colombia (hombre)", "es-CO-GonzaloNeural"),
    ("Dalia · México (mujer)", "es-MX-DaliaNeural"),
    ("Elvira · España (mujer)", "es-ES-ElviraNeural"),
    ("Elena · Argentina (mujer)", "es-AR-ElenaNeural"),
]
SECCIONES = [
    ("GENERAL", "Comportamiento y forma de hablar"),
    ("ORBE", "Apariencia de la interfaz holográfica"),
    ("VOZ", "Síntesis de voz y efectos"),
    ("MICRÓFONO", "Captura y reconocimiento de voz"),
    ("INTELIGENCIA", "Modelos de IA y claves de acceso"),
    ("SPOTIFY", "Control de música (Premium)"),
    ("DISCORD", "Micrófono y canales de voz"),
    ("SISTEMA", "Versión y actualizaciones"),
]


# --- Colores ---------------------------------------------------------------------

def asegurar_servidor_ollama(ruta: str) -> None:
    """Para descargar modelos Ollama tiene que estar abierto: si no, lo abre sin ventana."""
    import socket
    import time as _t

    try:
        socket.create_connection(("127.0.0.1", 11434), timeout=1).close()
        return
    except OSError:
        pass
    subprocess.Popen([ruta, "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, creationflags=0x08000000 if os.name == "nt" else 0)
    for _ in range(30):
        _t.sleep(0.5)
        try:
            socket.create_connection(("127.0.0.1", 11434), timeout=1).close()
            return
        except OSError:
            pass

def rgb(h: str):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def hexa(c) -> str:
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(v))) for v in c)


def mezclar(color: str, otro: str, k: float) -> str:
    a, b = rgb(color), rgb(otro)
    return hexa(tuple(a[i] * (1 - k) + b[i] * k for i in range(3)))


# --- Archivo .env -------------------------------------------------------------------
def leer_env() -> str:
    if not ENV.exists():
        shutil.copy(EJEMPLO, ENV)
    return ENV.read_text(encoding="utf-8")


def valor(texto: str, clave: str, defecto: str = "") -> str:
    m = re.search(rf"^{clave}=(.*)$", texto, flags=re.M)
    return m.group(1).strip() if m and m.group(1).strip() else defecto


def poner(texto: str, clave: str, nuevo: str) -> str:
    linea = f"{clave}={nuevo}"
    if re.search(rf"^{clave}=.*$", texto, flags=re.M):
        return re.sub(rf"^{clave}=.*$", lambda _: linea, texto, flags=re.M)
    return texto.rstrip() + "\n" + linea + "\n"


def programa_python(sin_consola: bool) -> str:
    exe = Path(sys.executable)
    if sin_consola and exe.with_name("pythonw.exe").exists():
        return str(exe.with_name("pythonw.exe"))
    if not sin_consola and exe.name.lower() == "pythonw.exe":
        return str(exe.with_name("python.exe"))
    return str(exe)


def abrir_en_consola(*argumentos: str) -> None:
    """Abre un script en una ventana de consola nueva (para ver lo que pasa)."""
    banderas = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    subprocess.Popen([programa_python(False), *argumentos], cwd=str(CARPETA), creationflags=banderas)


def _quitar_traza(variable, traza):
    try:
        variable.trace_remove("write", traza)
    except (tk.TclError, ValueError):
        pass


def chaflan(x1, y1, x2, y2, c=10):
    """Rectángulo con las esquinas cortadas (estilo HUD)."""
    return [x1 + c, y1, x2 - c, y1, x2, y1 + c, x2, y2 - c, x2 - c, y2, x1 + c, y2, x1, y2 - c, x1, y1 + c]


# --- Controles HUD ---------------------------------------------------------------------
class BotonHUD(tk.Canvas):
    """Botón biselado: relleno (principal) o con contorno."""

    def __init__(self, padre, texto, comando, acento, principal=False, fondo=PANEL):
        fuente = tkfont.Font(font=F_ETIQUETA)
        ancho = fuente.measure(texto.upper()) + 44
        super().__init__(padre, width=ancho, height=32, bg=fondo, highlightthickness=0, cursor="hand2")
        self.texto, self.comando, self.acento, self.principal = texto, comando, acento, principal
        self.ancho, self.encima = ancho, False
        self.bind("<Enter>", lambda e: self._hover(True))
        self.bind("<Leave>", lambda e: self._hover(False))
        self.bind("<Button-1>", lambda e: self.comando())
        self.dibujar()

    def _hover(self, valor):
        self.encima = valor
        self.dibujar()

    def dibujar(self):
        self.delete("all")
        a = self.acento()
        forma = chaflan(1, 1, self.ancho - 2, 30, 8)
        if self.principal:
            relleno = mezclar(a, "#ffffff", 0.25) if self.encima else a
            self.create_polygon(forma, fill=relleno, outline="")
            color_texto = "#02101a"
        else:
            relleno = mezclar(PANEL, a, 0.18) if self.encima else mezclar(PANEL, a, 0.06)
            self.create_polygon(forma, fill=relleno, outline=mezclar(a, PANEL, 0.35))
            color_texto = mezclar(a, "#ffffff", 0.35)
        self.create_text(self.ancho / 2, 16, text=self.texto.upper(), fill=color_texto, font=F_ETIQUETA)


class Interruptor(tk.Canvas):
    """Interruptor estilo panel: ACTIVO / INACTIVO."""

    def __init__(self, padre, variable: tk.BooleanVar, acento):
        super().__init__(padre, width=120, height=28, bg=PANEL, highlightthickness=0, cursor="hand2")
        self.var, self.acento = variable, acento
        self.bind("<Button-1>", lambda e: self.var.set(not self.var.get()))
        self._traza = self.var.trace_add("write", lambda *a: self.dibujar())
        self.bind("<Destroy>", lambda e: _quitar_traza(self.var, self._traza))
        self.dibujar()

    def dibujar(self):
        if not self.winfo_exists():
            return
        self.delete("all")
        a = self.acento()
        on = self.var.get()
        self.create_polygon(chaflan(1, 1, 118, 26, 7), fill=CAMPO, outline=mezclar(a, PANEL, 0.55 if on else 0.8))
        if on:
            self.create_polygon(chaflan(62, 4, 115, 23, 5), fill=a, outline="")
            self.create_text(88, 14, text="ON", fill="#02101a", font=F_ETIQUETA)
            self.create_text(33, 14, text="ACTIVO", fill=mezclar(a, "#ffffff", 0.3), font=F_DATO_CHICO)
        else:
            self.create_polygon(chaflan(4, 4, 57, 23, 5), fill="#1a2a38", outline="")
            self.create_text(30, 14, text="OFF", fill=TENUE, font=F_ETIQUETA)
            self.create_text(88, 14, text="INACTIVO", fill="#3d5466", font=F_DATO_CHICO)


class Deslizador(tk.Canvas):
    """Barra con marcas y lectura numérica."""

    def __init__(self, padre, variable: tk.DoubleVar, desde, hasta, paso, acento, formato="{:g}"):
        super().__init__(padre, width=300, height=34, bg=PANEL, highlightthickness=0, cursor="hand2")
        self.var, self.desde, self.hasta, self.paso = variable, desde, hasta, paso
        self.acento, self.formato = acento, formato
        self.x0, self.x1 = 8, 228
        for evento in ("<Button-1>", "<B1-Motion>"):
            self.bind(evento, self._mover)
        self.bind("<MouseWheel>", lambda e: self._sumar(self.paso if e.delta > 0 else -self.paso))
        self._traza = self.var.trace_add("write", lambda *a: self.dibujar())
        self.bind("<Destroy>", lambda e: _quitar_traza(self.var, self._traza))
        self.dibujar()

    def _poner(self, v):
        v = round(round((v - self.desde) / self.paso) * self.paso + self.desde, 4)
        self.var.set(max(self.desde, min(self.hasta, v)))

    def _sumar(self, d):
        self._poner(self.var.get() + d)

    def _mover(self, e):
        k = (min(max(e.x, self.x0), self.x1) - self.x0) / (self.x1 - self.x0)
        self._poner(self.desde + k * (self.hasta - self.desde))

    def dibujar(self):
        if not self.winfo_exists():
            return
        self.delete("all")
        a = self.acento()
        try:
            v = float(self.var.get())
        except (tk.TclError, ValueError):
            v = self.desde
        k = (v - self.desde) / ((self.hasta - self.desde) or 1)
        x = self.x0 + k * (self.x1 - self.x0)
        for i in range(21):  # marcas
            xi = self.x0 + i * (self.x1 - self.x0) / 20
            alto = 7 if i % 5 == 0 else 4
            self.create_line(xi, 25, xi, 25 + alto, fill=mezclar(a, PANEL, 0.55 if xi <= x else 0.82))
        self.create_line(self.x0, 18, self.x1, 18, fill="#16283a", width=4)
        self.create_line(self.x0, 18, x, 18, fill=a, width=4)
        self.create_polygon(x, 9, x + 7, 18, x, 27, x - 7, 18, fill=mezclar(a, "#ffffff", 0.45), outline=a)
        self.create_polygon(chaflan(240, 6, 298, 30, 5), fill=CAMPO, outline=mezclar(a, PANEL, 0.6))
        self.create_text(269, 18, text=self.formato.format(v), fill=a, font=F_DATO)


class Selector(tk.Canvas):
    """Lista desplegable HUD: muestra textos lindos y guarda el valor real."""

    def __init__(self, padre, variable: tk.StringVar, opciones, acento, ancho=300):
        super().__init__(padre, width=ancho, height=30, bg=PANEL, highlightthickness=0, cursor="hand2")
        self.var, self.opciones, self.acento, self.ancho = variable, opciones, acento, ancho
        self.bind("<Button-1>", self._abrir)
        self._traza = self.var.trace_add("write", lambda *a: self.dibujar())
        self.bind("<Destroy>", lambda e: _quitar_traza(self.var, self._traza))
        self.dibujar()

    def dibujar(self):
        if not self.winfo_exists():
            return
        self.delete("all")
        a = self.acento()
        texto = dict((v, t) for t, v in self.opciones).get(self.var.get(), self.var.get() or "—")
        self.create_polygon(chaflan(1, 1, self.ancho - 2, 28, 6), fill=CAMPO, outline=mezclar(a, PANEL, 0.55))
        self.create_text(12, 15, text=texto, fill=TEXTO, font=F_NORMAL, anchor="w")
        self.create_text(self.ancho - 16, 15, text="▾", fill=a, font=F_NORMAL)

    def _abrir(self, _):
        a = self.acento()
        menu = tk.Menu(self, tearoff=0, bg=CAMPO, fg=TEXTO, activebackground=mezclar(PANEL, a, 0.35),
                       activeforeground="#ffffff", font=F_NORMAL, bd=0, relief="flat")
        for t, v in self.opciones:
            menu.add_command(label=("▸ " if v == self.var.get() else "   ") + t,
                             command=lambda x=v: self.var.set(x))
        try:
            menu.tk_popup(self.winfo_rootx(), self.winfo_rooty() + 30)
        finally:
            menu.grab_release()


def campo(padre, variable, acento, ancho=30, oculto=False):
    a = acento()
    return tk.Entry(padre, textvariable=variable, width=ancho, bg=CAMPO, fg=TEXTO, insertbackground=a,
                    relief="flat", font=F_DATO, show="•" if oculto else "", highlightthickness=1,
                    highlightbackground=mezclar(a, PANEL, 0.6), highlightcolor=a)


# --- Ventana ---------------------------------------------------------------------------
class Ajustes:
    def __init__(self) -> None:
        self.texto = leer_env()
        self.root = tk.Tk()
        self.root.title("J.A.R.V.I.S. · Panel de control")
        self.root.configure(bg=FONDO)
        self.root.geometry(f"{ANCHO}x{ALTO}")
        self.root.resizable(False, False)

        v = lambda clave, defecto="": tk.StringVar(value=valor(self.texto, clave, defecto))
        b = lambda clave, defecto="si": tk.BooleanVar(
            value=valor(self.texto, clave, defecto).lower() not in ("no", "0", "false"))
        n = lambda clave, defecto: tk.DoubleVar(
            value=float(re.sub(r"[^\d.\-+]", "", valor(self.texto, clave, defecto) or defecto) or 0))

        # Cada variable = una línea del .env
        self.vars = {
            "JARVIS_TRATAMIENTO": v("JARVIS_TRATAMIENTO", "señor"),
            "JARVIS_PERSONALIDAD": v("JARVIS_PERSONALIDAD", "jarvis"),
            "JARVIS_TECLA": v("JARVIS_TECLA", "f9"),
            "JARVIS_ESPERA": n("JARVIS_ESPERA", "20"),
            "JARVIS_ATAJOS": b("JARVIS_ATAJOS"),
            "JARVIS_INTERRUMPIR": tk.StringVar(value={"si": "voz", "sí": "voz", "": "voz"}.get(
                valor(self.texto, "JARVIS_INTERRUMPIR", "voz").lower(), valor(self.texto, "JARVIS_INTERRUMPIR", "voz").lower())),
            "JARVIS_AURICULARES": b("JARVIS_AURICULARES", "no"),
            "JARVIS_CANCELAR_ECO": b("JARVIS_CANCELAR_ECO", "si"),
            "JARVIS_OLLAMA_AUTO": b("JARVIS_OLLAMA_AUTO", "si"),
            "JARVIS_COLOR_ORBE": v("JARVIS_COLOR_ORBE", "#50dcff"),
            "JARVIS_TAM_ORBE": n("JARVIS_TAM_ORBE", "1"),
            "JARVIS_POSICION_ORBE": v("JARVIS_POSICION_ORBE", "abajo_derecha"),
            "JARVIS_TEXTOS_ORBE": b("JARVIS_TEXTOS_ORBE"),
            "JARVIS_VOZ": v("JARVIS_VOZ", "neural"),
            "JARVIS_VOZ_NEURAL": v("JARVIS_VOZ_NEURAL", "es-MX-JorgeNeural"),
            "JARVIS_VOZ_TONO": n("JARVIS_VOZ_TONO", "-8"),
            "JARVIS_VOZ_RITMO": n("JARVIS_VOZ_RITMO", "-4"),
            "JARVIS_EFECTO": b("JARVIS_EFECTO"),
            "JARVIS_EFECTO_ECO": b("JARVIS_EFECTO_ECO", "no"),
            "JARVIS_MICROFONO": v("JARVIS_MICROFONO", ""),
            "JARVIS_UMBRAL": n("JARVIS_UMBRAL", "3"),
            "JARVIS_VOZ_A_TEXTO": v("JARVIS_VOZ_A_TEXTO", "groq"),
            "JARVIS_MODELO_VOZ": v("JARVIS_MODELO_VOZ", "whisper-large-v3"),
            "JARVIS_ACTIVACION_GROQ": b("JARVIS_ACTIVACION_GROQ"),
            "WHISPER_MODEL": v("WHISPER_MODEL", "small"),
            "JARVIS_GUARDAR_AUDIO": b("JARVIS_GUARDAR_AUDIO", "no"),
            "GROQ_API_KEY": v("GROQ_API_KEY", ""),
            "GROQ_MODEL": v("GROQ_MODEL", "openai/gpt-oss-120b"),
            "OLLAMA_MODEL": v("OLLAMA_MODEL", "qwen3.5:9b"),
            "OLLAMA_MODEL_JUEGO": v("OLLAMA_MODEL_JUEGO", ""),
            "JARVIS_DISPOSITIVO": v("JARVIS_DISPOSITIVO", "auto"),
            "JARVIS_JUEGOS": v("JARVIS_JUEGOS", ""),
            "SPOTIFY_CLIENT_ID": v("SPOTIFY_CLIENT_ID", ""),
            "DISCORD_TECLA_MICROFONO": v("DISCORD_TECLA_MICROFONO", "ctrl+shift+m"),
            "DISCORD_TECLA_AURICULARES": v("DISCORD_TECLA_AURICULARES", "ctrl+shift+d"),
            "DISCORD_CANAL": v("DISCORD_CANAL", ""),
            "DISCORD_ESPERA": n("DISCORD_ESPERA", "1.8"),
            "DISCORD_CLIENT_ID": v("DISCORD_CLIENT_ID", ""),
            "DISCORD_CLIENT_SECRET": v("DISCORD_CLIENT_SECRET", ""),
            "DISCORD_SERVIDOR": v("DISCORD_SERVIDOR", ""),
            "JARVIS_REPO": v("JARVIS_REPO", "ignacioabbate12/Jarvis"),
            "JARVIS_CIUDAD": v("JARVIS_CIUDAD", ""),
        }
        self.cambios = 0
        for clave, var in self.vars.items():
            var.trace_add("write", lambda *a, c=clave: self._marcar_cambio(c))

        self.seccion = "GENERAL"
        self._ultimo_acento = self.acento()
        self._mini = None
        self._preview = None
        self.lienzo = tk.Canvas(self.root, width=ANCHO, height=ALTO, bg=FONDO, highlightthickness=0)
        self.lienzo.pack()
        self._construir()
        self.mostrar("GENERAL")
        self.root.protocol("WM_DELETE_WINDOW", self._cerrar)
        self._tick_reloj()
        self._tick_mini()

    def acento(self) -> str:
        color = self.vars["JARVIS_COLOR_ORBE"].get()
        return color if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else "#50dcff"

    # --- fondo dibujado con Pillow ---
    def _fondo(self) -> ImageTk.PhotoImage:
        a = rgb(self.acento())
        img = Image.new("RGB", (ANCHO, ALTO), rgb(FONDO))
        d = ImageDraw.Draw(img)
        tenue = tuple(round(c * 0.09 + v * 0.91) for c, v in zip(a, rgb(FONDO)))
        for x in range(0, ANCHO, 26):
            d.line((x, 0, x, ALTO), fill=tenue)
        for y in range(0, ALTO, 26):
            d.line((0, y, ANCHO, y), fill=tenue)
        # resplandor detrás de la mini orbe
        brillo = Image.new("RGB", (ANCHO, ALTO), (0, 0, 0))
        ImageDraw.Draw(brillo).ellipse((-40, -60, 220, 160), fill=tuple(round(c * 0.35) for c in a))
        brillo = brillo.filter(ImageFilter.GaussianBlur(45))
        img = ImageChops.add(img, brillo)
        d = ImageDraw.Draw(img)
        medio = tuple(round(c * 0.45 + v * 0.55) for c, v in zip(a, rgb(FONDO)))
        fuerte = a

        def panel(x1, y1, x2, y2):
            d.polygon(chaflan(x1, y1, x2, y2, 14), fill=rgb(PANEL), outline=medio)
            L = 18
            for (cx, cy, sx, sy) in ((x1, y1 + 14, 1, 1), (x2, y1 + 14, -1, 1), (x1, y2 - 14, 1, -1), (x2, y2 - 14, -1, -1)):
                d.line((cx, cy, cx, cy + sy * L), fill=fuerte, width=2)
            d.line((x1 + 14, y1, x1 + 14 + 60, y1), fill=fuerte, width=2)
            d.line((x2 - 14 - 60, y2, x2 - 14, y2), fill=fuerte, width=2)

        # línea del encabezado con muescas
        d.line((24, 96, ANCHO - 24, 96), fill=medio)
        d.line((24, 96, 260, 96), fill=fuerte, width=2)
        for x in range(ANCHO - 230, ANCHO - 24, 8):
            d.line((x, 92, x, 96), fill=medio)
        panel(24, 112, 226, ALTO - 78)          # navegación
        panel(242, 112, ANCHO - 24, ALTO - 78)  # contenido
        d.line((24, ALTO - 62, ANCHO - 24, ALTO - 62), fill=tenue)
        self._fondo_pil = img
        return ImageTk.PhotoImage(img)

    def _construir(self):
        c = self.lienzo
        self._foto_fondo = self._fondo()
        self.i_fondo = c.create_image(0, 0, anchor="nw", image=self._foto_fondo)
        self.i_mini = c.create_image(58, 50)
        self.i_titulo = c.create_text(104, 34, text="J . A . R . V . I . S", anchor="w", font=F_TITULO,
                                      fill=self.acento())
        self.i_sub = c.create_text(106, 66, text="PANEL DE CONTROL  //  CONFIGURACIÓN DEL SISTEMA",
                                   anchor="w", font=F_DATO_CHICO, fill=TENUE)
        self.i_reloj = c.create_text(ANCHO - 26, 34, text="", anchor="e", font=F_DATO, fill=TEXTO)
        self.i_online = c.create_text(ANCHO - 26, 60, text="● SISTEMAS EN LÍNEA", anchor="e",
                                      font=F_DATO_CHICO, fill=VERDE)
        self.i_codigo = c.create_text(256, ALTO - 90, text="", anchor="w", font=F_DATO_CHICO, fill="#2a4152")
        self.i_estado = c.create_text(26, ALTO - 38, text="✓ SINCRONIZADO CON .ENV", anchor="w",
                                      font=F_DATO_CHICO, fill=TENUE)

        # navegación
        self.nav = tk.Frame(c, bg=PANEL)
        c.create_window(40, 136, window=self.nav, anchor="nw", width=172)
        self._items_nav = {}
        for i, (nombre, _) in enumerate(SECCIONES, start=1):
            fila = tk.Frame(self.nav, bg=PANEL, cursor="hand2")
            fila.pack(fill="x", pady=2)
            barra = tk.Frame(fila, bg=PANEL, width=3)
            barra.pack(side="left", fill="y")
            num = tk.Label(fila, text=f"{i:02d}", font=F_DATO_CHICO, bg=PANEL, fg="#2f4a5c", padx=8, pady=8)
            num.pack(side="left")
            etiqueta = tk.Label(fila, text=nombre, font=F_NAV, bg=PANEL, fg=TENUE, anchor="w")
            etiqueta.pack(side="left", fill="x", expand=True)
            for w in (fila, num, etiqueta):
                w.bind("<Button-1>", lambda e, x=nombre: self.mostrar(x))
                w.bind("<Enter>", lambda e, x=nombre: self._hover_nav(x, True))
                w.bind("<Leave>", lambda e, x=nombre: self._hover_nav(x, False))
            self._items_nav[nombre] = (fila, barra, num, etiqueta)

        # contenido
        self.contenido = tk.Frame(c, bg=PANEL)
        c.create_window(262, 128, window=self.contenido, anchor="nw", width=ANCHO - 24 - 262 - 14,
                        height=ALTO - 78 - 128 - 30)

        # botones de abajo
        self.botones = [
            BotonHUD(c, "Cerrar", self._cerrar, self.acento, fondo=FONDO),
            BotonHUD(c, "Guardar y reiniciar Jarvis", self.guardar_y_reiniciar, self.acento, True, FONDO),
            BotonHUD(c, "Guardar", self.guardar, self.acento, fondo=FONDO),
        ]
        x = ANCHO - 24
        for bt in self.botones:
            c.create_window(x, ALTO - 38, window=bt, anchor="e")
            x -= bt.ancho + 10

    def _hover_nav(self, nombre, encima):
        if nombre != self.seccion:
            self._items_nav[nombre][3].config(fg=TEXTO if encima else TENUE)

    def _pintar_nav(self):
        a = self.acento()
        for nombre, (fila, barra, num, etiqueta) in self._items_nav.items():
            activo = nombre == self.seccion
            fondo = mezclar(PANEL, a, 0.12) if activo else PANEL
            for w in (fila, num, etiqueta):
                w.config(bg=fondo)
            barra.config(bg=a if activo else PANEL)
            num.config(fg=a if activo else "#2f4a5c")
            etiqueta.config(fg=TEXTO if activo else TENUE)

    def _repintar(self):
        """Aplica el color de acento nuevo a todo el panel."""
        a = self.acento()
        self._foto_fondo = self._fondo()
        self.lienzo.itemconfigure(self.i_fondo, image=self._foto_fondo)
        self.lienzo.itemconfigure(self.i_titulo, fill=a)
        for bt in self.botones:
            bt.dibujar()
        self._pintar_nav()
        for w in self.contenido.winfo_children():
            self._repintar_widget(w)

    def _repintar_widget(self, w):
        if isinstance(w, (BotonHUD, Interruptor, Deslizador, Selector)):
            w.dibujar()
        elif isinstance(w, tk.Entry):
            a = self.acento()
            w.config(insertbackground=a, highlightbackground=mezclar(a, PANEL, 0.6), highlightcolor=a)
        elif getattr(w, "_es_acento", False):
            w.config(fg=self.acento())
        elif getattr(w, "_es_linea", False):
            w.config(bg=mezclar(self.acento(), PANEL, 0.5))
        for hijo in w.winfo_children():
            self._repintar_widget(hijo)

    def _marcar_cambio(self, clave):
        self.cambios += 1
        self.lienzo.itemconfigure(self.i_estado, text=f"● {self.cambios} CAMBIO(S) SIN GUARDAR", fill=AMBAR)
        if clave == "JARVIS_COLOR_ORBE" and self.acento() != self._ultimo_acento:
            self._ultimo_acento = self.acento()
            self._repintar()

    # --- animaciones ---
    def _tick_reloj(self):
        ahora = datetime.datetime.now()
        dias = ["LUN", "MAR", "MIÉ", "JUE", "VIE", "SÁB", "DOM"]
        meses = ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC"]
        self.lienzo.itemconfigure(
            self.i_reloj, text=f"{ahora:%H:%M:%S}   {dias[ahora.weekday()]} {ahora.day:02d} {meses[ahora.month - 1]}")
        self.lienzo.itemconfigure(self.i_codigo, text=f"SYS.CFG // {self.seccion} // 0x{ahora.second * 977 % 65535:04X}")
        self.root.after(1000, self._tick_reloj)

    def _tick_mini(self):
        try:
            import interfaz

            if self._mini is None:
                self._mini = interfaz.OrbeHUD()
                self._mini.mostrar_textos = False
                self._t0 = time.time()
            interfaz.aplicar_color(self.acento())
            t = time.time() - self._t0
            im = self._mini.cuadro("escuchando", 0.3 + 0.25 * abs(math.sin(t * 1.7)), 0, t, "", "", "", 0, "")
            h = self._mini
            caja = (h.cx - h.DIAMETRO // 2 - 20, h.cy - h.DIAMETRO // 2 - 20,
                    h.cx + h.DIAMETRO // 2 + 20, h.cy + h.DIAMETRO // 2 + 20)
            im = im.crop(caja).resize((84, 84), Image.BICUBIC)
            # Se dibuja encima del pedazo de fondo que tiene atrás: sin bordes visibles.
            base = self._fondo_pil.crop((58 - 42, 50 - 42, 58 + 42, 50 + 42)).convert("RGBA")
            base.alpha_composite(im)
            self._foto_mini = ImageTk.PhotoImage(base.convert("RGB"))
            self.lienzo.itemconfigure(self.i_mini, image=self._foto_mini)
            self.root.after(60, self._tick_mini)
        except Exception:  # noqa: BLE001  (sin interfaz.py, sin mini orbe)
            pass

    # --- secciones ---
    def mostrar(self, nombre: str):
        self.seccion = nombre
        self._pintar_nav()
        self._preview = None
        for w in self.contenido.winfo_children():
            w.destroy()
        descripcion = dict(SECCIONES)[nombre]
        cab = tk.Frame(self.contenido, bg=PANEL)
        cab.pack(fill="x", pady=(4, 0))
        t = tk.Label(cab, text=f"▸ {nombre}", font=F_SECCION, bg=PANEL, fg=self.acento())
        t._es_acento = True
        t.pack(side="left")
        tk.Label(cab, text=f"   {descripcion.upper()}", font=F_DATO_CHICO, bg=PANEL, fg=TENUE).pack(
            side="left", pady=(6, 0))
        linea = tk.Frame(self.contenido, bg=mezclar(self.acento(), PANEL, 0.5), height=1)
        linea._es_linea = True
        linea.pack(fill="x", pady=(6, 8))
        {
            "GENERAL": self._general, "ORBE": self._orbe, "VOZ": self._voz, "MICRÓFONO": self._microfono,
            "INTELIGENCIA": self._inteligencia, "SPOTIFY": self._spotify, "DISCORD": self._discord,
            "SISTEMA": self._sistema,
        }[nombre]()

    def fila(self, etiqueta: str, ayuda: str = ""):
        f = tk.Frame(self.contenido, bg=PANEL)
        f.pack(fill="x", pady=5)
        f.columnconfigure(0, minsize=250)
        izq = tk.Frame(f, bg=PANEL)
        izq.grid(row=0, column=0, sticky="nw")
        tk.Label(izq, text=etiqueta.upper(), font=F_ETIQUETA, bg=PANEL, fg=TEXTO, anchor="w").pack(fill="x")
        if ayuda:
            tk.Label(izq, text=ayuda, font=F_AYUDA, bg=PANEL, fg=TENUE, anchor="w", justify="left",
                     wraplength=240).pack(fill="x")
        der = tk.Frame(f, bg=PANEL)
        der.grid(row=0, column=1, sticky="w", padx=(10, 0))
        return der

    def nota(self, texto: str):
        caja = tk.Frame(self.contenido, bg=mezclar(PANEL, self.acento(), 0.07),
                        highlightthickness=1, highlightbackground=mezclar(self.acento(), PANEL, 0.7))
        caja.pack(fill="x", pady=(0, 8))
        tk.Label(caja, text=texto, font=F_AYUDA, bg=caja["bg"], fg="#a9c4d4", justify="left",
                 wraplength=620, anchor="w").pack(fill="x", padx=12, pady=8)

    def boton(self, padre, texto, comando, principal=False):
        return BotonHUD(padre, texto, comando, self.acento, principal)

    def _general(self):
        campo(self.fila("Cómo te llama", "señor, señora, jefe, tu nombre…"),
              self.vars["JARVIS_TRATAMIENTO"], self.acento, 24).pack(anchor="w", ipady=4)
        Selector(self.fila("Personalidad"), self.vars["JARVIS_PERSONALIDAD"],
                 [("Formal, estilo película", "jarvis"), ("Informal, de vos", "normal")], self.acento).pack(anchor="w")
        Selector(self.fila("Tecla para hablar", "Mantenela apretada para hablarle"),
                 self.vars["JARVIS_TECLA"], [(f"F{i}", f"f{i}") for i in range(1, 13)], self.acento, 120
                 ).pack(anchor="w")
        Deslizador(self.fila("Tiempo despierto", "Segundos que te escucha tras hablarle"),
                   self.vars["JARVIS_ESPERA"], 5, 120, 5, self.acento, "{:g} s").pack(anchor="w")
        Interruptor(self.fila("Atajos instantáneos", "Acciones comunes sin esperar a la IA"),
                    self.vars["JARVIS_ATAJOS"], self.acento).pack(anchor="w")
        Selector(self.fila("Interrumpirlo", "Cómo cortarlo mientras habla"), self.vars["JARVIS_INTERRUMPIR"],
                 [("Hablándole encima", "voz"), ("Solo con \"no, no, no\"", "no_no_no"), ("Nunca", "no")],
                 self.acento).pack(anchor="w")
        Interruptor(self.fila("Uso auriculares", "Se corta al instante al hablarle"),
                    self.vars["JARVIS_AURICULARES"], self.acento).pack(anchor="w")

    def _orbe(self):
        cont = tk.Frame(self.contenido, bg=PANEL)
        cont.pack(fill="both", expand=True)
        der = tk.Frame(cont, bg=PANEL)
        der.pack(side="right", padx=(10, 6))
        izq = tk.Frame(cont, bg=PANEL)
        izq.pack(side="left", fill="both", expand=True)

        tk.Label(izq, text="COLOR DEL NÚCLEO", font=F_ETIQUETA, bg=PANEL, fg=TEXTO).pack(anchor="w", pady=(0, 4))
        grilla = tk.Frame(izq, bg=PANEL)
        grilla.pack(anchor="w")
        for i, (nombre, color) in enumerate(COLORES):
            celda = tk.Frame(grilla, bg=PANEL)
            celda.grid(row=i // 4, column=i % 4, padx=8, pady=4)
            muestra = tk.Canvas(celda, width=46, height=46, bg=PANEL, highlightthickness=0, cursor="hand2")
            elegido = color.lower() == self.acento().lower()
            hexagono = []
            for k in range(6):
                hexagono += [23 + 20 * math.cos(math.radians(60 * k + 30)), 23 + 20 * math.sin(math.radians(60 * k + 30))]
            muestra.create_polygon(hexagono, fill=color, outline="#ffffff" if elegido else "", width=2)
            if elegido:
                muestra.create_text(23, 23, text="✓", fill="#02101a", font=("Segoe UI", 12, "bold"))
            muestra.pack()
            muestra.bind("<Button-1>", lambda e, c=color: (self.vars["JARVIS_COLOR_ORBE"].set(c), self.mostrar("ORBE")))
            tk.Label(celda, text=nombre, font=F_DATO_CHICO, bg=PANEL, fg=TENUE).pack()
        fila = tk.Frame(izq, bg=PANEL)
        fila.pack(anchor="w", pady=(6, 10))
        self.boton(fila, "Elegir otro color…", self._elegir_color).pack(side="left")
        codigo = tk.Label(fila, textvariable=self.vars["JARVIS_COLOR_ORBE"], font=F_DATO, bg=PANEL, fg=self.acento())
        codigo._es_acento = True
        codigo.pack(side="left", padx=8)

        for etiqueta, control in (
            ("Tamaño", lambda p: Deslizador(p, self.vars["JARVIS_TAM_ORBE"], 0.6, 1.6, 0.1, self.acento, "{:.1f}x")),
            ("Posición", lambda p: Selector(p, self.vars["JARVIS_POSICION_ORBE"],
                                            [("Abajo a la derecha", "abajo_derecha"), ("Abajo a la izquierda", "abajo_izquierda"),
                                             ("Arriba a la derecha", "arriba_derecha"), ("Arriba a la izquierda", "arriba_izquierda"),
                                             ("Centro", "centro")], self.acento, 230)),
            ("Mostrar textos", lambda p: Interruptor(p, self.vars["JARVIS_TEXTOS_ORBE"], self.acento)),
        ):
            f = tk.Frame(izq, bg=PANEL)
            f.pack(fill="x", pady=4)
            tk.Label(f, text=etiqueta.upper(), font=F_ETIQUETA, bg=PANEL, fg=TEXTO, width=17, anchor="w").pack(side="left")
            control(f).pack(side="left")

        # Vista previa en vivo
        tk.Label(der, text="VISTA PREVIA // EN VIVO", font=F_DATO_CHICO, bg=PANEL, fg=TENUE).pack(anchor="w")
        self._lienzo_prev = tk.Canvas(der, width=220, height=290, bg="#02060a", highlightthickness=1,
                                      highlightbackground=mezclar(self.acento(), PANEL, 0.6))
        self._lienzo_prev.pack()
        self._img_prev = self._lienzo_prev.create_image(110, 145)
        try:
            from interfaz import OrbeHUD

            self._preview = OrbeHUD()
            self._t_prev = time.time()
            self._animar_preview()
        except Exception as e:  # noqa: BLE001
            self._lienzo_prev.create_text(110, 145, text=f"Sin vista previa\n({e})", fill=TENUE, font=F_AYUDA)

    def _animar_preview(self):
        if self._preview is None or not self._lienzo_prev.winfo_exists():
            return
        import interfaz

        interfaz.aplicar_color(self.acento())
        t = time.time() - self._t_prev
        self._preview.mostrar_textos = self.vars["JARVIS_TEXTOS_ORBE"].get()
        im = self._preview.cuadro("hablando", 0.4 + 0.35 * abs(math.sin(t * 3.1)), 0.5 + 0.3 * abs(math.sin(t * 5)),
                                  t, "", "¿qué hora es?", f"Son las {datetime.datetime.now():%H:%M}, "
                                  f"{self.vars['JARVIS_TRATAMIENTO'].get() or 'señor'}.", 1.0, "GPU")
        fondo = Image.new("RGBA", im.size, (2, 6, 10, 255))
        fondo.alpha_composite(im)
        fondo = fondo.resize((round(im.width * 0.62), round(im.height * 0.62)), Image.BICUBIC)
        self._foto_prev = ImageTk.PhotoImage(fondo)
        self._lienzo_prev.itemconfigure(self._img_prev, image=self._foto_prev)
        self.root.after(50, self._animar_preview)

    def _elegir_color(self):
        elegido = colorchooser.askcolor(color=self.acento(), title="Color de la orbe")[1]
        if elegido:
            self.vars["JARVIS_COLOR_ORBE"].set(elegido)
            self.mostrar("ORBE")

    def _voz(self):
        Selector(self.fila("Tipo de voz", "La neural suena natural pero necesita internet"),
                 self.vars["JARVIS_VOZ"], [("Neural (natural, con internet)", "neural"),
                                           ("Windows (sin internet)", "windows")], self.acento).pack(anchor="w")
        Selector(self.fila("Voz"), self.vars["JARVIS_VOZ_NEURAL"], VOCES, self.acento).pack(anchor="w")
        Deslizador(self.fila("Tono", "Negativo = más grave"), self.vars["JARVIS_VOZ_TONO"],
                   -20, 10, 1, self.acento, "{:+g} Hz").pack(anchor="w")
        Deslizador(self.fila("Ritmo", "Negativo = más pausado"), self.vars["JARVIS_VOZ_RITMO"],
                   -30, 30, 1, self.acento, "{:+g} %").pack(anchor="w")
        Interruptor(self.fila("Efecto de IA", "Brillo metálico sutil, estilo película"),
                    self.vars["JARVIS_EFECTO"], self.acento).pack(anchor="w")
        Interruptor(self.fila("Eco de sala", "Encima del efecto"), self.vars["JARVIS_EFECTO_ECO"],
                    self.acento).pack(anchor="w")
        Interruptor(self.fila("Cancelar su propio eco", "Con parlantes: el micrófono deja de oír a Jarvis"),
                    self.vars["JARVIS_CANCELAR_ECO"], self.acento).pack(anchor="w")
        self.boton(self.contenido, "▶  Guardar y probar esta voz", self._probar_voz, True).pack(anchor="w", pady=10)

    def _probar_voz(self):
        self.guardar()
        abrir_en_consola("probar_voz.py", self.vars["JARVIS_VOZ_NEURAL"].get())

    def _microfono(self):
        opciones = [("Predeterminado de Windows", "")]
        try:
            import sounddevice as sd

            vistos = set()
            for d in sd.query_devices():
                if d["max_input_channels"] > 0 and d["name"] not in vistos:
                    vistos.add(d["name"])
                    opciones.append((d["name"][:40], d["name"]))
        except Exception:  # noqa: BLE001
            pass
        actual = self.vars["JARVIS_MICROFONO"].get()
        if actual and actual not in [v for _, v in opciones]:
            opciones.append((actual[:40], actual))
        Selector(self.fila("Micrófono"), self.vars["JARVIS_MICROFONO"], opciones, self.acento).pack(anchor="w")
        Deslizador(self.fila("Umbral de activación", "Más alto = necesita más volumen (menos falsas alarmas)"),
                   self.vars["JARVIS_UMBRAL"], 1.5, 6, 0.5, self.acento, "{:.1f}").pack(anchor="w")
        Selector(self.fila("Reconocimiento de voz", "Groq entiende mucho mejor (necesita la clave)"),
                 self.vars["JARVIS_VOZ_A_TEXTO"], [("Groq (recomendado)", "groq"), ("Local (sin internet)", "local")],
                 self.acento).pack(anchor="w")
        Selector(self.fila("Modelo de Groq"), self.vars["JARVIS_MODELO_VOZ"],
                 [("Large v3 (más preciso)", "whisper-large-v3"),
                  ("Large v3 Turbo (más rápido)", "whisper-large-v3-turbo")], self.acento).pack(anchor="w")
        Interruptor(self.fila("\"Jarvis, wake up\" con Groq", "Detecta mejor la frase de activación"),
                    self.vars["JARVIS_ACTIVACION_GROQ"], self.acento).pack(anchor="w")
        Selector(self.fila("Modelo local", "Sin internet y para cortar con \"no, no, no\""),
                 self.vars["WHISPER_MODEL"], [("Small (equilibrado)", "small"), ("Base (rápido)", "base"),
                                              ("Medium (preciso, lento)", "medium")], self.acento).pack(anchor="w")
        Interruptor(self.fila("Guardar grabaciones", "Para revisar qué escuchó (carpeta grabaciones)"),
                    self.vars["JARVIS_GUARDAR_AUDIO"], self.acento).pack(anchor="w")
        self.boton(self.contenido, "🎙  Guardar y probar el micrófono",
                   lambda: (self.guardar(), abrir_en_consola("probar_microfono.py")), True).pack(anchor="w", pady=8)

    def _clave(self, padre, variable, probar=None):
        caja = tk.Frame(padre, bg=PANEL)
        caja.pack(anchor="w")
        entrada = campo(caja, variable, self.acento, 24, oculto=True)
        entrada.pack(side="left", ipady=5)

        def alternar():
            entrada.config(show="" if entrada.cget("show") else "•")

        self.boton(caja, "Ver", alternar).pack(side="left", padx=6)
        resultado = tk.Label(padre, text="", font=F_DATO_CHICO, bg=PANEL, fg=TENUE)
        if probar:
            self.boton(caja, "Probar", lambda: probar(resultado)).pack(side="left")
        resultado.pack(anchor="w", pady=(2, 0))

    def _probar_groq(self, etiqueta):
        clave = self.vars["GROQ_API_KEY"].get().strip()
        if not clave:
            etiqueta.config(text="✗ PEGÁ PRIMERO LA CLAVE", fg=ROJO)
            return
        etiqueta.config(text="… VERIFICANDO ENLACE CON GROQ", fg=TENUE)

        def tarea():
            try:
                import httpx

                r = httpx.get("https://api.groq.com/openai/v1/models",
                              headers={"Authorization": f"Bearer {clave}"}, timeout=10)
                ok = r.status_code == 200
                texto = "✓ ENLACE ESTABLECIDO: LA CLAVE FUNCIONA" if ok else f"✗ CLAVE RECHAZADA (ERROR {r.status_code})"
            except Exception as e:  # noqa: BLE001
                ok, texto = False, f"✗ SIN CONEXIÓN ({e.__class__.__name__})"
            self.root.after(0, lambda: etiqueta.winfo_exists() and etiqueta.config(text=texto, fg=VERDE if ok else ROJO))

        threading.Thread(target=tarea, daemon=True).start()

    def _inteligencia(self):
        der = self.fila("Clave de Groq", "Gratis en console.groq.com/keys")
        self._clave(der, self.vars["GROQ_API_KEY"], self._probar_groq)
        self.boton(der, "Conseguir una clave gratis ↗",
                   lambda: webbrowser.open("https://console.groq.com/keys")).pack(anchor="w", pady=(4, 0))
        campo(self.fila("Modelo de Groq", "Para las preguntas elaboradas"), self.vars["GROQ_MODEL"],
              self.acento, 28).pack(anchor="w", ipady=4)
        der = self.fila("Modelo local (Ollama)", "El que controla la PC")
        caja = tk.Frame(der, bg=PANEL)
        caja.pack(anchor="w")
        campo(caja, self.vars["OLLAMA_MODEL"], self.acento, 18).pack(side="left", ipady=4)
        self.boton(caja, "Descargar", self._descargar_modelo).pack(side="left", padx=6)
        Interruptor(self.fila("Abrir y cerrar Ollama", "Se abre con Jarvis y se cierra con él"),
                    self.vars["JARVIS_OLLAMA_AUTO"], self.acento).pack(anchor="w")
        campo(self.fila("Modelo mientras jugás", "Vacío = el mismo. Uno chico responde más rápido"),
              self.vars["OLLAMA_MODEL_JUEGO"], self.acento, 18).pack(anchor="w", ipady=4)
        Selector(self.fila("Dónde corre el modelo"), self.vars["JARVIS_DISPOSITIVO"],
                 [("Automático (placa, y RAM al jugar)", "auto"), ("Siempre en la placa", "gpu"),
                  ("Siempre en la RAM", "cpu")], self.acento).pack(anchor="w")
        campo(self.fila("Juegos extra", "Procesos que no se detectan solos, separados por coma"),
              self.vars["JARVIS_JUEGOS"], self.acento, 28).pack(anchor="w", ipady=4)

    def _descargar_modelo(self):
        modelo = self.vars["OLLAMA_MODEL"].get().strip()
        ollama = shutil.which("ollama") or str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Ollama/ollama.exe")
        banderas = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
        try:
            asegurar_servidor_ollama(ollama)
            subprocess.Popen(["cmd", "/k", ollama, "pull", modelo], creationflags=banderas)
        except Exception as e:  # noqa: BLE001
            self.lienzo.itemconfigure(self.i_estado, text=f"✗ NO PUDE ABRIR OLLAMA: {e}", fill=ROJO)

    def _spotify(self):
        self.nota("Necesita Spotify Premium. Pasos (una sola vez):\n"
                  "1. Abrí el panel de desarrolladores y tocá «Create app».\n"
                  "2. Redirect URI: http://127.0.0.1:8888/callback (tocá Add), marcá «Web API» y guardá.\n"
                  "3. En la app > Settings, copiá el Client ID y pegalo acá abajo.\n"
                  "4. Tocá «Conectar mi cuenta» e iniciá sesión en el navegador.")
        self.boton(self.contenido, "Abrir panel de desarrolladores ↗",
                   lambda: webbrowser.open("https://developer.spotify.com/dashboard")).pack(anchor="w", pady=(0, 8))
        self._clave(self.fila("Client ID"), self.vars["SPOTIFY_CLIENT_ID"])
        conectado = (CARPETA / ".spotify_token").exists()
        f = self.fila("Estado de la cuenta")
        tk.Label(f, text="● CONECTADA" if conectado else "○ SIN CONECTAR", font=F_DATO, bg=PANEL,
                 fg=VERDE if conectado else TENUE).pack(anchor="w")
        self.boton(self.contenido, "Guardar y conectar mi cuenta", self._conectar_spotify, True).pack(anchor="w", pady=10)

    def _conectar_spotify(self):
        if not self.vars["SPOTIFY_CLIENT_ID"].get().strip():
            self.lienzo.itemconfigure(self.i_estado, text="✗ PEGÁ PRIMERO EL CLIENT ID DE SPOTIFY", fill=ROJO)
            return
        self.guardar()
        abrir_en_consola("conectar_spotify.py")

    def _discord(self):
        self.nota("1. En el portal: «New Application» (nombre: Jarvis).   2. OAuth2: copiá el Client ID y, con "
                  "«Reset Secret», el Client Secret.   3. OAuth2 > Redirects: agregá http://localhost y guardá.   "
                  "4. Pegá los datos, tocá «Conectar mi Discord» y en Discord tocá «Autorizar».")
        f = self.fila("Client ID")
        caja = tk.Frame(f, bg=PANEL)
        caja.pack(anchor="w")
        campo(caja, self.vars["DISCORD_CLIENT_ID"], self.acento, 24).pack(side="left", ipady=4)
        self.boton(caja, "Portal ↗", lambda: webbrowser.open("https://discord.com/developers/applications")
                   ).pack(side="left", padx=6)
        self._clave(self.fila("Client Secret"), self.vars["DISCORD_CLIENT_SECRET"])
        conectado = (CARPETA / ".discord_token").exists()
        f = self.fila("Estado")
        caja = tk.Frame(f, bg=PANEL)
        caja.pack(anchor="w")
        tk.Label(caja, text="● CONECTADO" if conectado else "○ SIN CONECTAR", font=F_DATO, bg=PANEL,
                 fg=VERDE if conectado else TENUE).pack(side="left", padx=(0, 10))
        self.boton(caja, "Conectar mi Discord", self._conectar_discord, True).pack(side="left")
        campo(self.fila("Servidor preferido", "Si hay canales repetidos entre servidores"),
              self.vars["DISCORD_SERVIDOR"], self.acento, 24).pack(anchor="w", ipady=4)
        f = self.fila("Atajos de respaldo", "Silenciar / ensordecer, si no hay conexión directa")
        caja = tk.Frame(f, bg=PANEL)
        caja.pack(anchor="w")
        campo(caja, self.vars["DISCORD_TECLA_MICROFONO"], self.acento, 13).pack(side="left", ipady=4)
        campo(caja, self.vars["DISCORD_TECLA_AURICULARES"], self.acento, 13).pack(side="left", ipady=4, padx=6)

    def _conectar_discord(self):
        if not (self.vars["DISCORD_CLIENT_ID"].get().strip() and self.vars["DISCORD_CLIENT_SECRET"].get().strip()):
            self.lienzo.itemconfigure(self.i_estado, text="✗ PEGÁ PRIMERO EL CLIENT ID Y EL CLIENT SECRET", fill=ROJO)
            return
        self.guardar()
        abrir_en_consola("conectar_discord.py")

    def _sistema(self):
        version = (CARPETA / "version.txt").read_text(encoding="utf-8").strip() \
            if (CARPETA / "version.txt").exists() else "desconocida"
        f = self.fila("Versión instalada")
        tk.Label(f, text=version, font=F_DATO, bg=PANEL, fg=self.acento()).pack(anchor="w")
        campo(self.fila("Tu ciudad", "Para el clima (\"¿cómo está el clima?\")"),
              self.vars["JARVIS_CIUDAD"], self.acento, 24).pack(anchor="w", ipady=4)
        campo(self.fila("Repositorio de GitHub", "De donde se bajan las actualizaciones (usuario/repo o el link)"),
              self.vars["JARVIS_REPO"], self.acento, 34).pack(anchor="w", ipady=4)
        self.nota("Actualizar baja la última versión, reemplaza solo los archivos del programa y guarda una copia "
                  "de los anteriores en la carpeta «respaldos». Tus claves, tus sesiones de Spotify y Discord y "
                  "tus ajustes no se tocan. Si hay opciones nuevas, se agregan solas.")
        caja = tk.Frame(self.contenido, bg=PANEL)
        caja.pack(anchor="w", pady=6)
        self.boton(caja, "⟳  Guardar y buscar actualizaciones", self._actualizar, True).pack(side="left")
        self.boton(caja, "Abrir carpeta de Jarvis", lambda: os.startfile(str(CARPETA)) if os.name == "nt"
                   else None).pack(side="left", padx=8)

    def _actualizar(self):
        if not self.vars["JARVIS_REPO"].get().strip():
            self.lienzo.itemconfigure(self.i_estado, text="✗ PEGÁ PRIMERO EL LINK DEL REPOSITORIO", fill=ROJO)
            return
        self.guardar()
        abrir_en_consola("actualizar.py")

    # --- guardar ---
    def _formato(self, clave: str, var) -> str:
        if isinstance(var, tk.BooleanVar):
            return "si" if var.get() else "no"
        if clave == "JARVIS_VOZ_TONO":
            return f"{int(var.get()):+d}Hz"
        if clave == "JARVIS_VOZ_RITMO":
            return f"{int(var.get()):+d}%"
        if isinstance(var, tk.DoubleVar):
            numero = var.get()
            return str(int(numero)) if float(numero).is_integer() else f"{numero:.1f}"
        return var.get().strip()

    def guardar(self) -> None:
        texto = leer_env()
        for clave, var in self.vars.items():
            texto = poner(texto, clave, self._formato(clave, var))
        ENV.write_text(texto, encoding="utf-8")
        self.texto = texto
        self.cambios = 0
        self.lienzo.itemconfigure(self.i_estado, text="✓ GUARDADO // REINICIÁ JARVIS PARA APLICAR", fill=VERDE)

    def guardar_y_reiniciar(self) -> None:
        self.guardar()
        cerrados = 0
        try:
            import psutil

            for p in psutil.process_iter(["pid", "cmdline"]):
                linea = p.info.get("cmdline") or []
                if p.info["pid"] != os.getpid() and any(str(a).lower().endswith("jarvis.py") for a in linea):
                    p.terminate()
                    cerrados += 1
            time.sleep(1.0)
        except Exception:  # noqa: BLE001
            pass
        subprocess.Popen([programa_python(True), str(CARPETA / "jarvis.py")], cwd=str(CARPETA))
        texto = "✓ GUARDADO // REINICIANDO JARVIS…" if cerrados else "✓ GUARDADO // INICIANDO JARVIS…"
        self.lienzo.itemconfigure(self.i_estado, text=texto, fill=VERDE)

    def _cerrar(self):
        if self.cambios:
            from tkinter import messagebox

            r = messagebox.askyesnocancel("J.A.R.V.I.S.", "Hay cambios sin guardar. ¿Guardarlos?")
            if r is None:
                return
            if r:
                self.guardar()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    if os.name == "nt":
        try:
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa: BLE001
            pass
    Ajustes().run()
