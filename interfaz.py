"""
Interfaz de Jarvis: una orbe holográfica que flota sola sobre el escritorio,
sin ventana ni fondo.

- Arrastrala con el clic izquierdo.
- Clic derecho: menú (escribir un comando, mostrar/ocultar textos, tamaño, cerrar).
- Doble clic: muestra u oculta los textos de abajo.

En Windows usa una ventana "con capas" (transparencia por píxel), así el brillo
de la orbe se mezcla con lo que haya detrás. Solo usa Tkinter y Pillow.
"""

import ctypes
import math
import os
import queue
import random
import sys
import textwrap
import time
import tkinter as tk

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ---------------------------------------------------------------------------
# Estados: color principal, intensidad, velocidad de giro, texto
# ---------------------------------------------------------------------------
ESTADOS = {
    "iniciando":  ((90, 170, 230), 0.75, 0.6, "INICIANDO SISTEMAS"),
    "dormido":    ((55, 130, 200), 0.55, 0.25, "EN ESPERA"),
    "escuchando": ((80, 220, 255), 1.00, 0.8, "ESCUCHANDO"),
    "pensando":   ((150, 210, 255), 1.00, 3.0, "PROCESANDO"),
    "hablando":   ((95, 235, 255), 1.00, 1.1, "RESPONDIENDO"),
    "juego":      ((55, 130, 200), 0.55, 0.25, "MODO JUEGO"),
    "error":      ((255, 95, 90), 1.00, 0.5, "ERROR"),
}
ACTIVOS = ("escuchando", "pensando", "hablando")
COLOR_POR_DEFECTO = "#50dcff"


def _hex_a_rgb(texto: str):
    texto = (texto or "").strip().lstrip("#")
    if len(texto) != 6:
        return None
    try:
        return tuple(int(texto[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return None


def aplicar_color(hex_color: str) -> None:
    """Arma los colores de cada estado a partir de un solo color elegido."""
    base = _hex_a_rgb(hex_color) or _hex_a_rgb(COLOR_POR_DEFECTO)

    def aclarar(c, k):
        return tuple(round(v + (255 - v) * k) for v in c)

    def oscurecer(c, k):
        return tuple(round(v * k) for v in c)

    for estado, color in (("escuchando", base), ("hablando", aclarar(base, 0.15)),
                          ("pensando", aclarar(base, 0.40)), ("dormido", oscurecer(base, 0.68)),
                          ("juego", oscurecer(base, 0.68)), ("iniciando", oscurecer(base, 0.85))):
        _, intensidad, velocidad, texto = ESTADOS[estado]
        ESTADOS[estado] = (color, intensidad, velocidad, texto)
    # Si la orbe ya es roja, el error se muestra en ámbar para diferenciarlo.
    rojo = base[0] > 180 and base[1] < 120 and base[2] < 120
    _, intensidad, velocidad, texto = ESTADOS["error"]
    ESTADOS["error"] = ((255, 170, 40) if rojo else (255, 95, 90), intensidad, velocidad, texto)


aplicar_color(os.getenv("JARVIS_COLOR_ORBE", COLOR_POR_DEFECTO))


def _fuente(nombres, tam):
    for nombre in nombres:
        try:
            return ImageFont.truetype(nombre, tam)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=tam)
    except TypeError:
        return ImageFont.load_default()


# ---------------------------------------------------------------------------
# Dibujo (solo Pillow: se puede probar sin ventana)
# ---------------------------------------------------------------------------
class OrbeHUD:
    """Dibuja cada cuadro de la orbe con fondo transparente (RGBA)."""

    ANCHO = 340
    ALTO = 450
    DIAMETRO = 260
    SUPER = 2          # se dibuja al doble y se achica: bordes suaves
    BARRAS = 96        # barritas del ecualizador circular

    def __init__(self) -> None:
        self.cx, self.cy = self.ANCHO // 2, 40 + self.DIAMETRO // 2
        self.angulo = 0.0
        self.barras = [0.0] * self.BARRAS
        self.nivel = 0.0
        self.estado_previo = "iniciando"
        self.cambio_estado = 0.0
        self.mostrar_textos = os.getenv("JARVIS_TEXTOS_ORBE", "si").strip().lower() not in ("no", "0", "false")
        self.titulo_f = _fuente(["bahnschrift.ttf", "segoeui.ttf", "DejaVuSans.ttf"], 17)
        self.estado_f = _fuente(["bahnschrift.ttf", "segoeui.ttf", "DejaVuSans.ttf"], 10)
        self.texto_f = _fuente(["segoeui.ttf", "DejaVuSans.ttf"], 12)
        self._nucleos: dict = {}
        self._placa = self._crear_placa()

    # --- piezas fijas ---
    def _crear_placa(self):
        """Disco de "vidrio oscuro" detrás de la orbe: se lee bien sobre
        fondos claros y oscuros."""
        import numpy as np

        lado = self.DIAMETRO + 60
        y, x = np.mgrid[0:lado, 0:lado]
        r = np.hypot(x - lado / 2, y - lado / 2) / (self.DIAMETRO / 2)
        alfa = np.clip(1.0 - (r - 0.80) / 0.32, 0, 1) ** 1.4 * 175
        img = np.zeros((lado, lado, 4), np.uint8)
        img[..., 0], img[..., 1], img[..., 2] = 3, 9, 16
        img[..., 3] = alfa.astype(np.uint8)
        return Image.fromarray(img, "RGBA")

    def _nucleo(self, color, intensidad):
        clave = (color, intensidad)
        if clave in self._nucleos:
            return self._nucleos[clave]
        n = 256
        img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        pasos = 64
        for i in range(pasos, 0, -1):
            f = i / pasos                      # 1 = borde, 0 = centro
            r = n / 2 * f
            blanco = (1 - f) ** 1.8
            c = tuple(round(color[k] + (255 - color[k]) * blanco) for k in range(3))
            a = round(255 * intensidad * min(1.0, (1 - f) ** 1.3 * 1.7))
            d.ellipse((n / 2 - r, n / 2 - r, n / 2 + r, n / 2 + r), fill=(*c, a))
        self._nucleos[clave] = img
        return img

    # --- un cuadro ---
    def cuadro(self, estado, nivel_mic, nivel_voz, t, aviso, vos, jarvis, alfa_texto, dispositivo):
        color, intensidad, velocidad, texto_estado = ESTADOS.get(estado, ESTADOS["dormido"])
        if estado != self.estado_previo:
            if estado in ACTIVOS and self.estado_previo not in ACTIVOS:
                self.cambio_estado = t      # "pulso" al despertarse
            self.estado_previo = estado

        # Nivel que mueve la orbe
        if estado == "hablando":
            objetivo = nivel_voz
        elif estado == "pensando":
            objetivo = 0.35 + 0.2 * math.sin(t * 5)
        else:
            objetivo = nivel_mic * (1.0 if estado == "escuchando" else 0.5)
        self.nivel += (objetivo - self.nivel) * 0.3
        nivel = max(0.0, min(1.0, self.nivel))
        respiracion = 0.5 + 0.5 * math.sin(t * 1.6)
        self.angulo = (self.angulo + velocidad * (1 + nivel * 1.5)) % 360

        S = self.SUPER
        D = self.DIAMETRO * S
        R = D / 2
        capa = Image.new("RGBA", (D, D), (0, 0, 0, 0))
        d = ImageDraw.Draw(capa)
        c0 = R

        def col(a):
            return (*color, max(0, min(255, round(a * intensidad))))

        def anillo(radio, ancho, a, ini=0, fin=360):
            r = radio * R
            d.arc((c0 - r, c0 - r, c0 + r, c0 + r), ini, fin, fill=col(a), width=max(1, round(ancho * S)))

        def raya(ang, r1, r2, a, ancho=1.0):
            rad = math.radians(ang)
            x1, y1 = c0 + math.cos(rad) * r1 * R, c0 + math.sin(rad) * r1 * R
            x2, y2 = c0 + math.cos(rad) * r2 * R, c0 + math.sin(rad) * r2 * R
            d.line((x1, y1, x2, y2), fill=col(a), width=max(1, round(ancho * S)))

        g = self.angulo
        # 1) Bisel exterior y marcas de grados
        anillo(0.985, 1.0, 70)
        for i in range(120):
            ang = i * 3 + g * 0.25
            if i % 10 == 0:
                raya(ang, 0.875, 0.95, 230, 1.6)
            elif i % 2 == 0:
                raya(ang, 0.91, 0.95, 120, 1.0)
        # 2) Anillo grueso segmentado (gira al revés)
        for k in range(4):
            ini = k * 90 - g * 0.6
            anillo(0.82, 6.5, 200, ini, ini + 58)
            anillo(0.82, 6.5, 90, ini + 64, ini + 70)
        # 3) Anillo punteado fino
        for k in range(48):
            ini = k * 7.5 + g * 1.1
            anillo(0.735, 1.4, 150, ini, ini + 3.2)
        # 4) Ecualizador circular: barritas que siguen la voz
        for i in range(self.BARRAS):
            ruido = 0.55 + 0.45 * math.sin(t * 7.1 + i * 1.7) * math.sin(t * 3.3 + i * 0.9)
            if estado == "pensando":   # barrido que da vueltas
                barrido = max(0.0, math.cos(math.radians(i * 360 / self.BARRAS - g * 3)))
                meta = 0.15 + 0.85 * barrido ** 6
            else:
                meta = 0.08 + 0.12 * respiracion * 0.5 + nivel * ruido
            self.barras[i] += (meta - self.barras[i]) * 0.35
            largo = 0.035 + 0.17 * self.barras[i]
            ang = i * 360 / self.BARRAS - 90
            raya(ang, 0.515, 0.515 + largo, 120 + 135 * min(1.0, self.barras[i] * 1.3), 1.8)
        # 5) Anillo interior y arcos rápidos
        anillo(0.48, 1.2, 160)
        for k in range(2):
            ini = k * 180 + g * 2.2
            anillo(0.415, 4.0, 180, ini, ini + 110)
        # 6) Pulso al despertarse
        dt = t - self.cambio_estado
        if 0 <= dt < 0.9:
            p = dt / 0.9
            anillo(0.45 + 0.55 * p, 3.0 * (1 - p) + 0.5, 255 * (1 - p) ** 1.5)

        # 7) Núcleo luminoso que late
        nucleo = self._nucleo(color, intensidad)
        tam = round(R * (0.62 + 0.22 * nivel + 0.04 * respiracion))
        n = nucleo.resize((tam, tam), Image.BILINEAR)
        capa.alpha_composite(n, dest=(round(c0 - tam / 2), round(c0 - tam / 2)))

        orbe = capa.resize((self.DIAMETRO, self.DIAMETRO), Image.LANCZOS)

        # Lienzo final con brillo difuso alrededor
        lienzo = Image.new("RGBA", (self.ANCHO, self.ALTO), (0, 0, 0, 0))
        x0, y0 = self.cx - self.DIAMETRO // 2, self.cy - self.DIAMETRO // 2
        base = Image.new("RGBA", (self.ANCHO, self.ALTO), (0, 0, 0, 0))
        base.alpha_composite(orbe, dest=(x0, y0))
        chico = base.resize((self.ANCHO // 4, self.ALTO // 4), Image.BILINEAR)
        brillo = chico.filter(ImageFilter.GaussianBlur(5)).resize((self.ANCHO, self.ALTO), Image.BILINEAR)
        r, gg, b, a = brillo.split()
        a = a.point(lambda v: min(255, int(v * (1.6 + 0.8 * nivel))))
        brillo = Image.merge("RGBA", (r, gg, b, a))
        p = self._placa
        lienzo.alpha_composite(p, dest=(self.cx - p.width // 2, self.cy - p.height // 2))
        lienzo.alpha_composite(brillo)
        lienzo.alpha_composite(base)

        if self.mostrar_textos:
            self._textos(lienzo, color, aviso or texto_estado, vos, jarvis, alfa_texto, dispositivo)
        return lienzo

    def _centrado(self, d, y, texto, fuente, relleno, sombra=True):
        ancho = d.textlength(texto, font=fuente)
        x = (self.ANCHO - ancho) / 2
        if sombra:
            for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
                d.text((x + dx, y + dy), texto, font=fuente, fill=(0, 6, 12, 150))
        d.text((x, y), texto, font=fuente, fill=relleno)

    def _textos(self, lienzo, color, estado_txt, vos, jarvis, alfa, dispositivo):
        d = ImageDraw.Draw(lienzo)
        y = self.cy + self.DIAMETRO // 2 + 14
        claro = tuple(min(255, c + 90) for c in color)
        self._centrado(d, y, "J . A . R . V . I . S", self.titulo_f, (*claro, 245))
        linea = estado_txt + (f"  ·  {dispositivo}" if dispositivo else "")
        self._centrado(d, y + 24, linea, self.estado_f, (*color, 220))

        if alfa <= 0 or not (vos or jarvis):
            return
        lineas = []
        if vos:
            lineas += [("vos", l) for l in textwrap.wrap("› " + vos, 44)[:1]]
        if jarvis:
            partes = textwrap.wrap(jarvis, 44)
            if len(partes) > 3:
                partes = partes[:3]
                partes[-1] = partes[-1][:41] + "…"
            lineas += [("jarvis", l) for l in partes]
        if not lineas:
            return
        alto_linea = 17
        y0 = y + 46
        caja = (14, y0 - 6, self.ANCHO - 14, y0 + alto_linea * len(lineas) + 4)
        d.rounded_rectangle(caja, radius=10, fill=(4, 10, 18, round(150 * alfa)),
                            outline=(*color, round(90 * alfa)), width=1)
        for i, (rol, l) in enumerate(lineas):
            relleno = (150, 175, 190, round(230 * alfa)) if rol == "vos" else (225, 248, 255, round(255 * alfa))
            self._centrado(d, y0 + i * alto_linea, l, self.texto_f, relleno, sombra=False)


# ---------------------------------------------------------------------------
# Ventana transparente (Windows)
# ---------------------------------------------------------------------------
class _VentanaCapas:
    """Muestra una imagen RGBA en una ventana con transparencia por píxel."""

    def __init__(self, root: tk.Tk, ancho: int, alto: int) -> None:
        from ctypes import wintypes as w

        self.ancho, self.alto = ancho, alto
        u, g = ctypes.windll.user32, ctypes.windll.gdi32
        self.u, self.g = u, g

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [("biSize", w.DWORD), ("biWidth", w.LONG), ("biHeight", w.LONG),
                        ("biPlanes", w.WORD), ("biBitCount", w.WORD), ("biCompression", w.DWORD),
                        ("biSizeImage", w.DWORD), ("biXPelsPerMeter", w.LONG),
                        ("biYPelsPerMeter", w.LONG), ("biClrUsed", w.DWORD), ("biClrImportant", w.DWORD)]

        class BLENDFUNCTION(ctypes.Structure):
            _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                        ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]

        u.GetParent.restype = w.HWND
        u.GetParent.argtypes = [w.HWND]
        u.GetWindowLongW.restype = ctypes.c_long
        u.GetWindowLongW.argtypes = [w.HWND, ctypes.c_int]
        u.SetWindowLongW.restype = ctypes.c_long
        u.SetWindowLongW.argtypes = [w.HWND, ctypes.c_int, ctypes.c_long]
        u.GetDC.restype = w.HDC
        u.GetDC.argtypes = [w.HWND]
        u.ReleaseDC.argtypes = [w.HWND, w.HDC]
        u.UpdateLayeredWindow.restype = w.BOOL
        u.UpdateLayeredWindow.argtypes = [w.HWND, w.HDC, ctypes.c_void_p, ctypes.POINTER(w.SIZE),
                                          w.HDC, ctypes.POINTER(w.POINT), w.COLORREF,
                                          ctypes.POINTER(BLENDFUNCTION), w.DWORD]
        g.CreateCompatibleDC.restype = w.HDC
        g.CreateCompatibleDC.argtypes = [w.HDC]
        g.CreateDIBSection.restype = w.HBITMAP
        g.CreateDIBSection.argtypes = [w.HDC, ctypes.c_void_p, w.UINT,
                                       ctypes.POINTER(ctypes.c_void_p), w.HANDLE, w.DWORD]
        g.SelectObject.restype = w.HGDIOBJ
        g.SelectObject.argtypes = [w.HDC, w.HGDIOBJ]
        g.DeleteObject.argtypes = [w.HGDIOBJ]
        g.DeleteDC.argtypes = [w.HDC]

        root.update_idletasks()
        self.hwnd = u.GetParent(root.winfo_id()) or root.winfo_id()
        estilo = u.GetWindowLongW(self.hwnd, -20)                      # GWL_EXSTYLE
        u.SetWindowLongW(self.hwnd, -20, estilo | 0x80000 | 0x80)     # LAYERED | TOOLWINDOW

        pantalla = u.GetDC(None)
        self.dc = g.CreateCompatibleDC(pantalla)
        u.ReleaseDC(None, pantalla)
        cab = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), ancho, -alto, 1, 32, 0, 0, 0, 0, 0, 0)
        self.bits = ctypes.c_void_p()
        self.bmp = g.CreateDIBSection(self.dc, ctypes.byref(cab), 0, ctypes.byref(self.bits), None, 0)
        if not self.bmp:
            raise OSError("no se pudo crear el bitmap")
        g.SelectObject(self.dc, self.bmp)
        self._size = w.SIZE(ancho, alto)
        self._origen = w.POINT(0, 0)
        self._mezcla = BLENDFUNCTION(0, 0, 255, 1)                      # AC_SRC_ALPHA

    def liberar(self) -> None:
        try:
            self.g.DeleteObject(self.bmp)
            self.g.DeleteDC(self.dc)
        except Exception:  # noqa: BLE001
            pass

    def mostrar(self, imagen: Image.Image) -> None:
        import numpy as np

        if imagen.size != (self.ancho, self.alto):
            imagen = imagen.resize((self.ancho, self.alto), Image.BICUBIC)
        a = np.asarray(imagen, dtype=np.uint16)
        alfa = a[..., 3:4]
        rgb = (a[..., :3] * alfa // 255).astype(np.uint8)              # alfa premultiplicado
        bgra = np.concatenate([rgb[..., ::-1], alfa.astype(np.uint8)], axis=2)
        datos = np.ascontiguousarray(bgra).tobytes()
        ctypes.memmove(self.bits, datos, len(datos))
        pantalla = self.u.GetDC(None)
        self.u.UpdateLayeredWindow(self.hwnd, pantalla, None, ctypes.byref(self._size), self.dc,
                                   ctypes.byref(self._origen), 0, ctypes.byref(self._mezcla), 2)
        self.u.ReleaseDC(None, pantalla)


# ---------------------------------------------------------------------------
# Interfaz (misma API que antes para jarvis.py)
# ---------------------------------------------------------------------------
class Interfaz:
    FPS = 30

    def __init__(self) -> None:
        if os.name == "nt":
            try:  # que Windows no la agrande borrosa en pantallas con escala
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:  # noqa: BLE001
                pass

        self.root = tk.Tk()
        self.root.title("J.A.R.V.I.S.")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)

        self.hud = OrbeHUD()
        try:
            escala_dpi = self.root.winfo_fpixels("1i") / 96
        except tk.TclError:
            escala_dpi = 1.0
        self.escala_base = max(0.5, escala_dpi * float(os.getenv("JARVIS_TAM_ORBE", "1")))
        self.escala = self.escala_base

        # Comunicación con el hilo de Jarvis
        self.cola: queue.Queue = queue.Queue()
        self.textos: queue.Queue = queue.Queue()
        self.fuente_nivel = lambda: 0.0       # micrófono
        self.fuente_nivel_voz = lambda: None  # voz de Jarvis (None = simulada)
        self.estado = "iniciando"
        self.aviso = ""
        self.dispositivo = ""
        self.msg_vos = ""
        self.msg_jarvis = ""
        self.t_mensaje = 0.0
        self._visible = True
        self._t0 = time.time()
        self._arrastre = None

        self._capas = None
        self._canvas = None
        self._aplicar_tamano(primera_vez=True)

        self.menu = tk.Menu(self.root, tearoff=0, bg="#0a1622", fg="#c9f3ff",
                            activebackground="#123a52", activeforeground="#ffffff", bd=0)
        self.menu.add_command(label="Escribir un comando…", command=self._pedir_texto)
        self.menu.add_command(label="Mostrar / ocultar textos", command=self._alternar_textos)
        self.menu.add_command(label="Orbe más chica / más grande", command=self._alternar_tamano)
        self.menu.add_command(label="Ajustes…", command=self._abrir_ajustes)
        self.menu.add_separator()
        self.menu.add_command(label="Cerrar Jarvis", command=self.root.destroy)

        for evento, funcion in (("<ButtonPress-1>", self._empezar_arrastre),
                                ("<B1-Motion>", self._arrastrar),
                                ("<Double-Button-1>", lambda e: self._alternar_textos()),
                                ("<Button-3>", self._abrir_menu)):
            self.root.bind(evento, funcion)

    # --- tamaño / modo de dibujo ---
    def _aplicar_tamano(self, primera_vez=False):
        ancho = round(self.hud.ANCHO * self.escala)
        alto = round(self.hud.ALTO * self.escala)
        if primera_vez:
            ancho_p, alto_p = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            posicion = os.getenv("JARVIS_POSICION_ORBE", "abajo_derecha").strip().lower()
            x = 20 if "izquierda" in posicion else ancho_p - ancho - 20
            y = 20 if "arriba" in posicion else alto_p - alto - 60
            if posicion == "centro":
                x, y = (ancho_p - ancho) // 2, (alto_p - alto) // 2
        else:
            x, y = self.root.winfo_x(), self.root.winfo_y()
        self.root.geometry(f"{ancho}x{alto}+{x}+{y}")
        if os.name == "nt":
            try:
                if self._capas:
                    self._capas.liberar()
                self._capas = _VentanaCapas(self.root, ancho, alto)
                return
            except Exception as e:  # noqa: BLE001
                print(f"  [interfaz] Sin transparencia por píxel ({e}); uso el modo simple.")
                self._capas = None
        # Plan B: fondo de un color que Windows vuelve invisible
        from PIL import ImageTk  # noqa: F401

        if self._canvas is None:
            self.root.configure(bg="#010203")
            try:
                self.root.attributes("-transparentcolor", "#010203")
            except tk.TclError:
                pass
            self._canvas = tk.Canvas(self.root, bg="#010203", highlightthickness=0, bd=0)
            self._canvas.pack(fill="both", expand=True)
            self._img_item = self._canvas.create_image(0, 0, anchor="nw")
            for evento, funcion in (("<ButtonPress-1>", self._empezar_arrastre),
                                    ("<B1-Motion>", self._arrastrar),
                                    ("<Double-Button-1>", lambda e: self._alternar_textos()),
                                    ("<Button-3>", self._abrir_menu)):
                self._canvas.bind(evento, funcion)
        self._canvas.configure(width=ancho, height=alto)

    def _mostrar(self, imagen: Image.Image):
        if self._capas:
            self._capas.mostrar(imagen)
            return
        from PIL import ImageTk

        ancho, alto = round(self.hud.ANCHO * self.escala), round(self.hud.ALTO * self.escala)
        fondo = Image.new("RGBA", imagen.size, (2, 6, 12, 255))
        fondo.alpha_composite(imagen)
        # Lo casi transparente se vuelve invisible; el resto, sobre fondo oscuro.
        mascara = imagen.split()[3].point(lambda v: 255 if v > 24 else 0)
        clave = Image.new("RGBA", imagen.size, (1, 2, 3, 255))
        final = Image.composite(fondo, clave, mascara).convert("RGB")
        if final.size != (ancho, alto):
            final = final.resize((ancho, alto), Image.BICUBIC)
        self._foto = ImageTk.PhotoImage(final)
        self._canvas.itemconfigure(self._img_item, image=self._foto)

    # --- API para el hilo de Jarvis ---
    def set_estado(self, estado: str) -> None:
        self.cola.put(("estado", estado))

    def set_aviso(self, texto: str) -> None:
        self.cola.put(("aviso", texto))

    def mensaje(self, rol: str, texto: str) -> None:
        self.cola.put(("mensaje", (rol, texto)))

    def set_dispositivo(self, texto: str) -> None:
        self.cola.put(("dispositivo", texto))

    def set_visible(self, visible: bool) -> None:
        self.cola.put(("visible", visible))

    def cerrar(self) -> None:
        self.cola.put(("cerrar", None))

    def run(self) -> None:
        self._tick()
        self.root.mainloop()

    # --- mouse y menú ---
    def _empezar_arrastre(self, e):
        self._arrastre = (e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y())

    def _arrastrar(self, e):
        if self._arrastre:
            dx, dy = self._arrastre
            self.root.geometry(f"+{e.x_root - dx}+{e.y_root - dy}")

    def _abrir_menu(self, e):
        try:
            self.menu.tk_popup(e.x_root, e.y_root)
        finally:
            self.menu.grab_release()

    def _abrir_ajustes(self):
        import subprocess
        from pathlib import Path

        programa = Path(sys.executable)
        sin_consola = programa.with_name("pythonw.exe")
        subprocess.Popen([str(sin_consola if sin_consola.exists() else programa),
                          str(Path(__file__).with_name("ajustes.py"))],
                         cwd=str(Path(__file__).parent))

    def _alternar_textos(self):
        self.hud.mostrar_textos = not self.hud.mostrar_textos

    def _alternar_tamano(self):
        self.escala = self.escala_base * (0.65 if self.escala == self.escala_base else 1.0)
        self._aplicar_tamano()

    def _pedir_texto(self):
        v = tk.Toplevel(self.root)
        v.title("Comando para Jarvis")
        v.configure(bg="#050a12")
        v.attributes("-topmost", True)
        v.resizable(False, False)
        tk.Label(v, text="¿Qué necesita?", bg="#050a12", fg="#7fe3ff",
                 font=("Bahnschrift", 11)).pack(padx=16, pady=(14, 6), anchor="w")
        entrada = tk.Entry(v, width=42, bg="#0a1622", fg="#e6faff", insertbackground="#5fd7ff",
                           relief="flat", font=("Segoe UI", 11), highlightthickness=1,
                           highlightbackground="#123a52", highlightcolor="#3fbfff")
        entrada.pack(padx=16, pady=(0, 14), ipady=5)

        def enviar(_=None):
            texto = entrada.get().strip()
            if texto:
                self.textos.put(texto)
            v.destroy()

        entrada.bind("<Return>", enviar)
        entrada.bind("<Escape>", lambda e: v.destroy())
        v.geometry(f"+{self.root.winfo_x()}+{max(0, self.root.winfo_y() - 110)}")
        v.after(50, entrada.focus_force)

    # --- bucle de animación ---
    def _tick(self):
        try:
            while True:
                tipo, dato = self.cola.get_nowait()
                if tipo == "estado" and dato in ESTADOS:
                    self.estado, self.aviso = dato, ""
                elif tipo == "aviso":
                    self.aviso = dato
                elif tipo == "mensaje":
                    rol, texto = dato
                    if rol == "vos":
                        self.msg_vos, self.msg_jarvis = texto, ""
                    else:
                        self.msg_jarvis = texto
                    self.t_mensaje = time.time()
                elif tipo == "dispositivo":
                    self.dispositivo = dato
                elif tipo == "visible" and dato != self._visible:
                    self._visible = dato
                    if dato:
                        self.root.deiconify()
                        self.root.attributes("-topmost", True)
                    else:
                        self.root.withdraw()
                elif tipo == "cerrar":
                    self.root.destroy()
                    return
        except queue.Empty:
            pass

        if self._visible:
            t = time.time() - self._t0
            try:
                nivel_mic = float(self.fuente_nivel())
            except Exception:  # noqa: BLE001
                nivel_mic = 0.0
            nivel_voz = None
            try:
                nivel_voz = self.fuente_nivel_voz()
            except Exception:  # noqa: BLE001
                pass
            if nivel_voz is None:  # voz sin nivel real: se simula
                nivel_voz = 0.45 + 0.35 * abs(math.sin(t * 7.3)) * random.uniform(0.6, 1.0)
            # Los textos se desvanecen 10 s después del último mensaje
            edad = time.time() - self.t_mensaje
            alfa = 1.0 if edad < 10 else max(0.0, 1 - (edad - 10) / 1.5)
            if self.estado in ("pensando", "hablando"):
                alfa = 1.0
            imagen = self.hud.cuadro(self.estado, nivel_mic, min(1.0, nivel_voz), t, self.aviso,
                                     self.msg_vos, self.msg_jarvis, alfa, self.dispositivo)
            self._mostrar(imagen)

        fps = self.FPS if self.estado in ACTIVOS else 15
        self.root.after(1000 // fps, self._tick)


if __name__ == "__main__":
    # Demo sin Jarvis: py interfaz.py
    import threading

    ui = Interfaz()

    def demo():
        for estado in ("iniciando", "dormido", "escuchando", "pensando", "hablando", "dormido"):
            ui.set_estado(estado)
            if estado == "pensando":
                ui.mensaje("vos", "abrí Spotify y poné música para programar")
            if estado == "hablando":
                ui.mensaje("jarvis", "Spotify en pantalla, señor. Le puse una lista tranquila.")
            time.sleep(3)

    threading.Thread(target=demo, daemon=True).start()
    ui.run()
    sys.exit(0)
