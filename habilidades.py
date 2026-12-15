"""
Habilidades extra de Jarvis:

- Navegador: pestañas, poner un video de YouTube directo, buscar dentro de
  sitios, y leer/resumir la página que estás viendo.
- Archivos y escritura: crear documentos, anotar cosas, dictar o redactar
  texto donde tengas el cursor.
- Investigaciones: busca en la web, lee varias páginas y arma un informe.
- Extras: recordatorios y temporizadores, clima, capturas de pantalla y
  usar lo que copiaste (leer, resumir o traducir).

Este módulo no depende de jarvis.py: jarvis le pasa lo que necesita con iniciar().
"""

import datetime
import html
import json
import os
import re
import threading
import time
import unicodedata
import webbrowser
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, quote, quote_plus, unquote, urlparse

CARPETA_JARVIS = Path(__file__).resolve().parent
NAVEGADOR_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")

# Lo que jarvis.py conecta al arrancar
_ia = None            # ia(prompt, sistema="", largo=1500) -> str
_decir = None         # decir(texto) -> habla ahora (para "investigando…")
_avisar = None        # avisar(texto) -> lo dice cuando pueda (recordatorios)
_documentos = None    # carpeta Documentos del usuario
_imagenes = None      # carpeta Imágenes del usuario
_al_frente = None     # al_frente() -> nombre del proceso que está adelante
_traer = None         # traer(proceso) -> pone esa ventana adelante
CIUDAD = ""


def iniciar(ia, decir, avisar, documentos: Path, imagenes: Path, al_frente, traer, ciudad: str = "") -> None:
    global _ia, _decir, _avisar, _documentos, _imagenes, _al_frente, _traer, CIUDAD
    _ia, _decir, _avisar = ia, decir, avisar
    _documentos, _imagenes = Path(documentos), Path(imagenes)
    _al_frente, _traer, CIUDAD = al_frente, traer, ciudad
    recordatorios.cargar()


def _normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", texto.lower()).strip()


def carpeta_jarvis() -> Path:
    """Documentos/Jarvis: donde se guardan archivos, notas e informes."""
    carpeta = (_documentos or Path.home() / "Documents") / "Jarvis"
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def _nombre_archivo(texto: str, largo: int = 50) -> str:
    texto = _normalizar(texto)
    texto = re.sub(r"[^a-z0-9 _-]", "", texto).strip().replace(" ", "_")
    return (texto[:largo] or "archivo").strip("_")


def _abrir(ruta) -> None:
    try:
        os.startfile(str(ruta))  # Windows
    except AttributeError:
        webbrowser.open(Path(ruta).as_uri())


# ---------------------------------------------------------------------------
# Portapapeles y teclado (Windows)
# ---------------------------------------------------------------------------
def leer_portapapeles() -> str:
    if os.name != "nt":
        return ""
    import ctypes
    from ctypes import wintypes

    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    u.OpenClipboard.argtypes = [wintypes.HWND]
    u.GetClipboardData.restype = wintypes.HANDLE
    u.GetClipboardData.argtypes = [wintypes.UINT]
    k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalLock.argtypes = [wintypes.HGLOBAL]
    k.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    for _ in range(10):
        if u.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        return ""
    try:
        h = u.GetClipboardData(13)  # CF_UNICODETEXT
        if not h:
            return ""
        p = k.GlobalLock(h)
        try:
            return ctypes.wstring_at(p) if p else ""
        finally:
            k.GlobalUnlock(h)
    finally:
        u.CloseClipboard()


def poner_portapapeles(texto: str) -> bool:
    if os.name != "nt":
        return False
    import ctypes
    from ctypes import wintypes

    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    k.GlobalAlloc.restype = wintypes.HGLOBAL
    k.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalLock.argtypes = [wintypes.HGLOBAL]
    k.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    u.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    u.SetClipboardData.restype = wintypes.HANDLE
    u.OpenClipboard.argtypes = [wintypes.HWND]
    datos = texto.encode("utf-16-le") + b"\x00\x00"
    h = k.GlobalAlloc(0x0042, len(datos))
    p = k.GlobalLock(h)
    ctypes.memmove(p, datos, len(datos))
    k.GlobalUnlock(h)
    for _ in range(10):
        if u.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        return False
    try:
        u.EmptyClipboard()
        return bool(u.SetClipboardData(13, h))
    finally:
        u.CloseClipboard()


def pegar_texto(texto: str) -> None:
    """Escribe el texto donde está el cursor (pegándolo: rápido y con tildes y renglones)."""
    import keyboard

    anterior = leer_portapapeles()
    if poner_portapapeles(texto):
        keyboard.send("ctrl+v")
        time.sleep(0.4)
        if anterior:
            poner_portapapeles(anterior)  # te devuelvo lo que tenías copiado
    else:
        keyboard.write(texto, delay=0.01)


# ---------------------------------------------------------------------------
# Web: descargar y extraer texto
# ---------------------------------------------------------------------------
class _Extractor(HTMLParser):
    """Saca el texto legible de una página (sin menús, scripts ni estilos)."""

    IGNORAR = {"script", "style", "noscript", "svg", "nav", "footer", "header", "aside", "form", "button"}
    BLOQUES = {"p", "h1", "h2", "h3", "h4", "li", "td", "th", "blockquote", "pre", "dd", "dt", "div", "section", "article"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.partes: list[str] = []
        self.ignorar = 0
        self.titulo = ""
        self._en_titulo = False

    def handle_starttag(self, tag, attrs):
        if tag in self.IGNORAR:
            self.ignorar += 1
        elif tag == "title":
            self._en_titulo = True
        elif tag in self.BLOQUES or tag == "br":
            self.partes.append("\n")

    def handle_endtag(self, tag):
        if tag in self.IGNORAR and self.ignorar:
            self.ignorar -= 1
        elif tag == "title":
            self._en_titulo = False

    def handle_data(self, data):
        if self._en_titulo:
            self.titulo += data
        elif not self.ignorar:
            self.partes.append(data)

    def texto(self) -> str:
        bruto = "".join(self.partes)
        lineas = [re.sub(r"\s+", " ", l).strip() for l in bruto.split("\n")]
        return "\n".join(l for l in lineas if len(l) > 30 or (l and l[-1] in ".:?!"))


def descargar_texto(url: str, limite: int = 12000) -> tuple[str, str]:
    """(título, texto) de una página web."""
    import httpx

    r = httpx.get(url, headers={"User-Agent": NAVEGADOR_UA, "Accept-Language": "es-AR,es;q=0.9,en;q=0.6"},
                  timeout=12, follow_redirects=True)
    r.raise_for_status()
    if "html" not in r.headers.get("content-type", "html"):
        return url, r.text[:limite]
    e = _Extractor()
    e.feed(r.text)
    return html.unescape(e.titulo.strip()) or url, e.texto()[:limite]


def buscar_web(consulta: str, cantidad: int = 6) -> list[dict]:
    """Resultados de búsqueda [{titulo, url, resumen}] (DuckDuckGo, sin clave).
    Si falla, usa Wikipedia."""
    import httpx

    resultados = []
    try:
        r = httpx.post("https://html.duckduckgo.com/html/", data={"q": consulta, "kl": "ar-es"},
                       headers={"User-Agent": NAVEGADOR_UA}, timeout=12, follow_redirects=True)
        resultados = parsear_duckduckgo(r.text)
    except Exception as e:  # noqa: BLE001
        print(f"  [web] DuckDuckGo no respondió ({e.__class__.__name__}).")
    if not resultados:
        try:
            r = httpx.get("https://es.wikipedia.org/w/api.php", params={
                "action": "query", "list": "search", "srsearch": consulta, "format": "json", "srlimit": cantidad},
                headers={"User-Agent": "Jarvis/1.0"}, timeout=12)
            for item in r.json().get("query", {}).get("search", []):
                titulo = item["title"]
                resultados.append({"titulo": titulo, "url": f"https://es.wikipedia.org/wiki/{quote(titulo.replace(' ', '_'))}",
                                   "resumen": re.sub(r"<[^>]+>", "", item.get("snippet", ""))})
        except Exception as e:  # noqa: BLE001
            print(f"  [web] Wikipedia tampoco respondió ({e.__class__.__name__}).")
    return resultados[:cantidad]


def parsear_duckduckgo(pagina: str) -> list[dict]:
    resultados = []
    bloques = re.findall(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>(.*?)(?=<a[^>]+class="result__a"|$)',
                         pagina, flags=re.S)
    for enlace, titulo, resto in bloques:
        enlace = html.unescape(enlace)
        if "duckduckgo.com/l/" in enlace:
            enlace = unquote(parse_qs(urlparse(enlace if enlace.startswith("http") else "https:" + enlace).query)
                             .get("uddg", [enlace])[0])
        if "duckduckgo.com/y.js" in enlace or not enlace.startswith("http"):
            continue  # anuncios
        resumen = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', resto, flags=re.S)
        limpiar = lambda t: html.unescape(re.sub(r"<[^>]+>", "", t)).strip()
        resultados.append({"titulo": limpiar(titulo), "url": enlace,
                           "resumen": limpiar(resumen.group(1)) if resumen else ""})
    return resultados


# ---------------------------------------------------------------------------
# 1. Navegador
# ---------------------------------------------------------------------------
NAVEGADORES = ("chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "opera_gx.exe", "vivaldi.exe")
ACCIONES_NAVEGADOR = {
    "nueva_pestana": ("ctrl+t", "Abrí una pestaña nueva."),
    "cerrar_pestana": ("ctrl+w", "Cerré la pestaña."),
    "reabrir_pestana": ("ctrl+shift+t", "Reabrí la última pestaña que cerraste."),
    "siguiente_pestana": ("ctrl+tab", "Pasé a la pestaña siguiente."),
    "anterior_pestana": ("ctrl+shift+tab", "Volví a la pestaña anterior."),
    "atras": ("alt+left", "Volví a la página anterior."),
    "adelante": ("alt+right", "Fui a la página siguiente."),
    "recargar": ("f5", "Recargué la página."),
    "bajar": ("page down", "Bajé."),
    "subir": ("page up", "Subí."),
    "arriba_de_todo": ("home", "Fui al principio de la página."),
    "abajo_de_todo": ("end", "Fui al final de la página."),
    "acercar": ("ctrl+plus", "Agrandé la página."),
    "alejar": ("ctrl+minus", "Achiqué la página."),
    "zoom_normal": ("ctrl+0", "Dejé la página en tamaño normal."),
    "pantalla_completa": ("f11", "Pantalla completa activada o desactivada."),
    "guardar_favorito": ("ctrl+d", "Abrí la ventana para guardar en favoritos."),
}


def _navegador_al_frente() -> bool:
    if _al_frente and _al_frente() in NAVEGADORES:
        return True
    if _traer:
        for nav in NAVEGADORES:
            if _traer(nav):
                return True
    return False


def navegador(accion: str) -> str:
    """Controla el navegador que tenés abierto (Chrome, Edge, Firefox…).

    Args:
        accion: una de: "nueva_pestana", "cerrar_pestana", "reabrir_pestana",
            "siguiente_pestana", "anterior_pestana", "atras", "adelante",
            "recargar", "bajar", "subir", "arriba_de_todo", "abajo_de_todo",
            "acercar", "alejar", "zoom_normal", "pantalla_completa",
            "guardar_favorito".
    """
    import keyboard

    accion = _normalizar(accion).replace(" ", "_")
    if accion not in ACCIONES_NAVEGADOR:
        return "No conozco esa acción del navegador."
    if not _navegador_al_frente():
        return "No encontré ningún navegador abierto."
    tecla, respuesta = ACCIONES_NAVEGADOR[accion]
    keyboard.send(tecla)
    return respuesta


def youtube_reproducir(busqueda: str) -> str:
    """Busca un video en YouTube y lo pone directamente (el primer resultado).

    Args:
        busqueda: Qué video poner, por ejemplo "trailer de Dune 2" o "lofi para estudiar".
    """
    import httpx

    r = httpx.get("https://www.youtube.com/results", params={"search_query": busqueda},
                  headers={"User-Agent": NAVEGADOR_UA, "Accept-Language": "es-AR,es;q=0.9"}, timeout=12)
    ids = re.findall(r'"videoId":"([\w-]{11})"', r.text)
    titulos = re.findall(r'"title":\{"runs":\[\{"text":"(.*?)"\}', r.text)
    if not ids:
        webbrowser.open("https://www.youtube.com/results?search_query=" + quote_plus(busqueda))
        return f"No pude elegir un video, así que abrí la búsqueda de {busqueda} en YouTube."
    webbrowser.open(f"https://www.youtube.com/watch?v={ids[0]}")
    titulo = json.loads(f'"{titulos[0]}"') if titulos else busqueda
    return f"Puse en YouTube: {titulo}."


SITIOS_BUSQUEDA = {
    "youtube": "https://www.youtube.com/results?search_query={q}",
    "google": "https://www.google.com/search?q={q}",
    "imagenes": "https://www.google.com/search?tbm=isch&q={q}",
    "google imagenes": "https://www.google.com/search?tbm=isch&q={q}",
    "noticias": "https://news.google.com/search?q={q}&hl=es-419",
    "google maps": "https://www.google.com/maps/search/{q}",
    "maps": "https://www.google.com/maps/search/{q}",
    "mapa": "https://www.google.com/maps/search/{q}",
    "wikipedia": "https://es.wikipedia.org/w/index.php?search={q}",
    "mercado libre": "https://listado.mercadolibre.com.ar/{q_guion}",
    "mercadolibre": "https://listado.mercadolibre.com.ar/{q_guion}",
    "amazon": "https://www.amazon.com/s?k={q}",
    "github": "https://github.com/search?q={q}",
    "reddit": "https://www.reddit.com/search/?q={q}",
    "steam": "https://store.steampowered.com/search/?term={q}",
    "twitch": "https://www.twitch.tv/search?term={q}",
    "spotify": "https://open.spotify.com/search/{q_ruta}",
    "netflix": "https://www.netflix.com/search?q={q}",
    "traductor": "https://translate.google.com/?sl=auto&tl=es&text={q}",
    "twitter": "https://x.com/search?q={q}",
    "x": "https://x.com/search?q={q}",
}


def buscar_en_sitio(sitio: str, busqueda: str) -> str:
    """Busca algo dentro de un sitio web y abre los resultados.

    Args:
        sitio: "youtube", "google", "imagenes", "noticias", "maps", "wikipedia",
            "mercado libre", "amazon", "github", "reddit", "steam", "twitch",
            "spotify", "netflix", "traductor" o "twitter".
        busqueda: Lo que hay que buscar.
    """
    clave = _normalizar(sitio).replace("á", "a")
    plantilla = SITIOS_BUSQUEDA.get(clave)
    if plantilla is None:
        webbrowser.open("https://www.google.com/search?q=" + quote_plus(f"{busqueda} site:{clave}"))
        return f"Busqué {busqueda} en {sitio} a través de Google."
    url = plantilla.format(q=quote_plus(busqueda), q_guion=quote(busqueda.strip().replace(" ", "-")),
                           q_ruta=quote(busqueda))
    webbrowser.open(url)
    return f"Busqué {busqueda} en {sitio}."


def _url_pestana_actual() -> str:
    """Copia la dirección de la pestaña que estás viendo (Ctrl+L, Ctrl+C)."""
    import keyboard

    if not _navegador_al_frente():
        return ""
    anterior = leer_portapapeles()
    poner_portapapeles("")
    keyboard.send("ctrl+l")
    time.sleep(0.25)
    keyboard.send("ctrl+c")
    time.sleep(0.3)
    keyboard.send("esc")
    url = leer_portapapeles().strip()
    if anterior:
        poner_portapapeles(anterior)
    return url if re.match(r"^https?://", url) else ""


def leer_pagina(pedido: str) -> str:
    """Lee la página que tenés abierta en el navegador y hace lo que pidas con
    ella: resumirla, responder una pregunta sobre ella, traducirla, etc.

    Args:
        pedido: Qué hacer con la página, por ejemplo "resumila" o
            "¿qué dice sobre los precios?".
    """
    url = _url_pestana_actual()
    if not url:
        return "No pude ver qué página tenés abierta. Poné el navegador adelante y probá de nuevo."
    titulo, texto = descargar_texto(url)
    if len(texto) < 200:
        return "Esa página no tiene texto que pueda leer (puede necesitar iniciar sesión)."
    respuesta = _ia(f"Página: {titulo}\nDirección: {url}\n\nContenido:\n{texto}\n\nPedido del usuario: {pedido}",
                    "Respondé en español, de forma hablada (sin markdown ni listas), en un párrafo de 2 a 6 "
                    "oraciones, usando solo lo que dice la página.", 900)
    return respuesta or "No pude procesar la página."


# ---------------------------------------------------------------------------
# 2. Archivos, notas y escritura
# ---------------------------------------------------------------------------
def crear_archivo(descripcion: str, formato: str) -> str:
    """Crea un archivo nuevo con el contenido que pidas y lo abre. Se guarda
    en Documentos/Jarvis.

    Args:
        descripcion: Qué tiene que contener, por ejemplo "una lista de compras
            para un asado para 10 personas" o "una carta de renuncia formal".
        formato: "txt", "word", "markdown", "csv" (tabla para Excel) o "html".
    """
    formato = _normalizar(formato)
    extension = {"word": "docx", "docx": "docx", "documento": "docx", "markdown": "md", "md": "md",
                 "csv": "csv", "excel": "csv", "tabla": "csv", "html": "html", "pagina": "html"}.get(formato, "txt")
    indicaciones = {
        "csv": "Devolvé SOLO un CSV con encabezados, separado por comas, sin explicaciones.",
        "html": "Devolvé SOLO un documento HTML completo y prolijo, con estilos simples.",
        "md": "Devolvé SOLO el contenido en Markdown.",
    }.get(extension, "Devolvé SOLO el contenido del documento, en texto plano, bien organizado con títulos y párrafos.")
    contenido = _ia(f"Escribí: {descripcion}", f"Sos un asistente que redacta documentos en español. {indicaciones} "
                    "En la primera línea poné un título corto (sin símbolos).", 2500)
    if not contenido:
        return "No pude generar el contenido del archivo."
    contenido = re.sub(r"^```\w*\n|\n```$", "", contenido.strip())
    titulo = re.sub(r"^[#\s*]+", "", contenido.splitlines()[0]).strip()[:60] or descripcion[:40]
    ruta = carpeta_jarvis() / f"{_nombre_archivo(titulo)}.{extension}"
    n = 2
    while ruta.exists():
        ruta = ruta.with_name(f"{_nombre_archivo(titulo)}_{n}.{extension}")
        n += 1
    if extension == "docx":
        try:
            from docx import Document

            doc = Document()
            for linea in contenido.splitlines():
                limpia = linea.strip()
                if not limpia:
                    continue
                if limpia.startswith("#") or limpia == contenido.splitlines()[0].strip():
                    doc.add_heading(limpia.lstrip("# "), level=1 if limpia == contenido.splitlines()[0].strip() else 2)
                elif re.match(r"^[-*•] ", limpia):
                    doc.add_paragraph(limpia[2:], style="List Bullet")
                else:
                    doc.add_paragraph(limpia.replace("**", ""))
            doc.save(ruta)
        except ImportError:
            ruta = ruta.with_suffix(".txt")
            ruta.write_text(contenido, encoding="utf-8")
    else:
        ruta.write_text(contenido, encoding="utf-8-sig" if extension == "csv" else "utf-8")
    _abrir(ruta)
    return f"Creé el archivo {ruta.name} en Documentos, carpeta Jarvis, y lo abrí."


def anotar(texto: str) -> str:
    """Anota algo en tu archivo de notas (Documentos/Jarvis/Notas.md).

    Args:
        texto: Lo que hay que anotar.
    """
    ruta = carpeta_jarvis() / "Notas.md"
    with ruta.open("a", encoding="utf-8") as f:
        f.write(f"- **{datetime.datetime.now():%d/%m/%Y %H:%M}** — {texto.strip()}\n")
    return "Lo anoté."


def leer_notas(cantidad: int) -> str:
    """Lee tus últimas notas.

    Args:
        cantidad: Cuántas notas leer (por ejemplo 5).
    """
    ruta = carpeta_jarvis() / "Notas.md"
    if not ruta.exists():
        return "Todavía no tenés notas."
    notas = [re.sub(r"\*\*|^- ", "", l).strip() for l in ruta.read_text(encoding="utf-8").splitlines() if l.strip()]
    ultimas = notas[-max(1, int(cantidad or 5)):]
    inicio = "Tu última nota: " if len(ultimas) == 1 else f"Tus últimas {len(ultimas)} notas: "
    return inicio + ". ".join(re.sub(r"^.*? — ", "", n).rstrip(".") for n in ultimas) + "."


def escribir(texto: str, redactar: bool) -> str:
    """Escribe texto donde tengas el cursor (en cualquier programa).

    Args:
        texto: Si redactar es False, el texto exacto a escribir (dictado). Si
            redactar es True, la instrucción de qué redactar, por ejemplo "un
            mail a mi jefe diciendo que llego 10 minutos tarde".
        redactar: True para que la IA redacte el texto; False para escribirlo tal cual.
    """
    if redactar:
        texto = _ia(f"Redactá: {texto}", "Escribí SOLO el texto pedido, listo para pegar, en español, natural y "
                    "bien escrito. Sin comillas, sin explicaciones, sin asunto salvo que lo pidan.", 1200)
        if not texto:
            return "No pude redactar el texto."
    time.sleep(0.3)
    pegar_texto(texto.strip())
    return "Listo, lo escribí." if not redactar else "Listo, lo redacté y lo escribí."


# ---------------------------------------------------------------------------
# 3. Investigaciones
# ---------------------------------------------------------------------------
def _markdown_a_html(md: str, titulo: str) -> str:
    """Conversión simple de Markdown a una página prolija."""
    def en_linea(t):
        t = html.escape(t)
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
        t = re.sub(r"\[(.+?)\]\((https?://[^\s)]+)\)", r'<a href="\2">\1</a>', t)
        return re.sub(r"(?<![\"'>])(https?://[^\s<]+)", r'<a href="\1">\1</a>', t)

    cuerpo, en_lista = [], False
    for linea in md.splitlines():
        l = linea.rstrip()
        es_item = re.match(r"^\s*[-*•] |\s*\d+\. ", l)
        if en_lista and not es_item:
            cuerpo.append("</ul>")
            en_lista = False
        if m := re.match(r"^(#{1,3}) (.+)", l):
            n = len(m.group(1))
            cuerpo.append(f"<h{n}>{en_linea(m.group(2))}</h{n}>")
        elif es_item:
            if not en_lista:
                cuerpo.append("<ul>")
                en_lista = True
            item = re.sub(r"^\s*([-*•]|\d+\.) ", "", l)
            cuerpo.append(f"<li>{en_linea(item)}</li>")
        elif l.strip():
            cuerpo.append(f"<p>{en_linea(l)}</p>")
    if en_lista:
        cuerpo.append("</ul>")
    estilo = ("body{font-family:Segoe UI,system-ui,sans-serif;max-width:860px;margin:40px auto;padding:0 24px;"
              "line-height:1.65;color:#1b2530;background:#fbfcfd}h1{color:#0b6c8f;border-bottom:2px solid #50dcff;"
              "padding-bottom:8px}h2{color:#0b6c8f;margin-top:32px}a{color:#0b7bb0}li{margin:4px 0}"
              ".pie{color:#7a8a96;font-size:13px;margin-top:40px}")
    fecha = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
    return (f"<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'><title>{html.escape(titulo)}</title>"
            f"<style>{estilo}</style></head><body>{''.join(cuerpo)}<p class='pie'>Informe de J.A.R.V.I.S. · "
            f"{fecha}</p></body></html>")


def investigar(tema: str) -> str:
    """Investiga un tema en internet: busca, lee varias páginas, arma un informe
    completo (se guarda y se abre) y te dice un resumen.

    Args:
        tema: Qué investigar, por ejemplo "mejores placas de video calidad precio".
    """
    from concurrent.futures import ThreadPoolExecutor

    if _decir:
        _decir("Investigando. Esto me lleva unos segundos.")
    resultados = buscar_web(tema, 8)
    if not resultados:
        return "No pude buscar en internet ahora. Revisá la conexión."

    def leer(res):
        try:
            titulo, texto = descargar_texto(res["url"], 2600)  # recortado: el plan gratis de Groq limita el texto por minuto
            return {**res, "titulo": titulo or res["titulo"], "texto": texto}
        except Exception:  # noqa: BLE001
            return {**res, "texto": ""}

    with ThreadPoolExecutor(max_workers=5) as grupo:
        paginas = [p for p in grupo.map(leer, resultados[:6]) if len(p.get("texto", "")) > 400][:4]
    if not paginas:  # al menos los resúmenes del buscador
        paginas = [{**r, "texto": r["resumen"]} for r in resultados]
    fuentes = "\n\n".join(f"[{i}] {p['titulo']} — {p['url']}\n{p['texto']}" for i, p in enumerate(paginas, 1))
    hoy = datetime.date.today().isoformat()
    informe = _ia(
        f"Tema: {tema}\nFecha de hoy: {hoy}\n\nFuentes:\n{fuentes}",
        "Sos un investigador. Con SOLO la información de las fuentes, escribí un informe en español, en Markdown: "
        "un título con #, una sección '## Resumen' de 3-4 oraciones, luego secciones con ## sobre los puntos "
        "importantes (con viñetas cuando sirva), una sección '## Conclusión' y al final '## Fuentes' con la "
        "lista numerada de títulos y direcciones. Citá las fuentes como [1], [2] en el texto. Si las fuentes no "
        "alcanzan o se contradicen, decilo.", 2200)
    if not informe:
        return "No pude armar el informe."
    titulo = re.sub(r"^#+\s*", "", informe.strip().splitlines()[0]).strip() or tema
    carpeta = carpeta_jarvis() / "Investigaciones"
    carpeta.mkdir(exist_ok=True)
    nombre = f"{datetime.date.today():%Y-%m-%d}_{_nombre_archivo(tema, 40)}"
    (carpeta / f"{nombre}.md").write_text(informe, encoding="utf-8")
    pagina = carpeta / f"{nombre}.html"
    pagina.write_text(_markdown_a_html(informe, titulo), encoding="utf-8")
    _abrir(pagina)
    # Lo que se dice en voz alta: la sección "Resumen" del informe, sin citas ni símbolos.
    m = re.search(r"##\s*Resumen\s*\n(.+?)(?=\n##|\Z)", informe, flags=re.S | re.I)
    hablado = m.group(1) if m else ""
    hablado = re.sub(r"\[\d+(?:,\s*\d+)*\]|[*_#`>]|https?://\S+", "", hablado)
    hablado = re.sub(r"\s+([.,;:])", r"\1", re.sub(r"\s+", " ", hablado)).strip()
    return (hablado or f"Terminé la investigación sobre {tema}.") + " Te dejé el informe completo abierto."


# ---------------------------------------------------------------------------
# 4. Extras: recordatorios, clima, capturas, portapapeles
# ---------------------------------------------------------------------------
class Recordatorios:
    ARCHIVO = CARPETA_JARVIS / ".recordatorios.json"

    def __init__(self):
        self.lista: list[dict] = []
        self.lock = threading.Lock()
        self._hilo = None

    def cargar(self):
        try:
            self.lista = json.loads(self.ARCHIVO.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.lista = []
        if self._hilo is None:
            self._hilo = threading.Thread(target=self._vigilar, daemon=True)
            self._hilo.start()

    def _guardar(self):
        try:
            self.ARCHIVO.write_text(json.dumps(self.lista, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    def agregar(self, cuando: float, mensaje: str):
        with self.lock:
            self.lista.append({"cuando": cuando, "mensaje": mensaje})
            self._guardar()

    def cancelar_todos(self) -> int:
        with self.lock:
            n = len(self.lista)
            self.lista = []
            self._guardar()
        return n

    def _vigilar(self):
        while True:
            time.sleep(2)
            ahora = time.time()
            with self.lock:
                vencidos = [r for r in self.lista if r["cuando"] <= ahora]
                if vencidos:
                    self.lista = [r for r in self.lista if r["cuando"] > ahora]
                    self._guardar()
            for r in vencidos:
                tarde = ahora - r["cuando"] > 120
                texto = f"Recordatorio: {r['mensaje']}" + (" (era para antes, mientras Jarvis estaba cerrado)." if tarde else "")
                if _avisar:
                    _avisar(texto)
                _notificacion("J.A.R.V.I.S. · Recordatorio", r["mensaje"])


recordatorios = Recordatorios()


def _notificacion(titulo: str, texto: str) -> None:
    """Muestra una notificación de Windows (además de decirlo en voz alta)."""
    if os.name != "nt":
        return
    import subprocess

    script = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime] > $null;"
        "$t=[Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
        "$x=$t.GetElementsByTagName('text');$x.Item(0).AppendChild($t.CreateTextNode($env:T1))>$null;"
        "$x.Item(1).AppendChild($t.CreateTextNode($env:T2))>$null;"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('J.A.R.V.I.S.').Show("
        "[Windows.UI.Notifications.ToastNotification]::new($t))")
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script],
                         env=dict(os.environ, T1=titulo, T2=texto), creationflags=0x08000000)
    except Exception:  # noqa: BLE001
        pass


def recordatorio(minutos: float, mensaje: str) -> str:
    """Programa un recordatorio o temporizador: Jarvis te avisa en voz alta
    (y con una notificación) cuando se cumple el tiempo.

    Args:
        minutos: En cuántos minutos avisar (por ejemplo 10, o 0.5 para 30 segundos).
        mensaje: Qué recordarte, por ejemplo "sacar la pizza del horno". Si es
            un temporizador sin mensaje, usá "se terminó el tiempo".
    """
    minutos = float(minutos)
    if minutos <= 0:
        return "Decime en cuánto tiempo querés que te avise."
    recordatorios.agregar(time.time() + minutos * 60, mensaje.strip() or "se terminó el tiempo")
    return f"Listo, te aviso {_cuando_texto(minutos)}."


def recordatorio_a_las(hora: int, minuto: int, mensaje: str) -> str:
    """Programa un recordatorio para una hora del día.

    Args:
        hora: Hora (0 a 23).
        minuto: Minuto (0 a 59).
        mensaje: Qué recordarte.
    """
    ahora = datetime.datetime.now()
    cuando = ahora.replace(hour=int(hora) % 24, minute=int(minuto) % 60, second=0, microsecond=0)
    if cuando <= ahora:
        cuando += datetime.timedelta(days=1)
    recordatorios.agregar(cuando.timestamp(), mensaje.strip() or "es la hora")
    dia = "hoy" if cuando.date() == ahora.date() else "mañana"
    return f"Listo, te aviso {dia} a las {cuando:%H:%M}."


def cancelar_recordatorios() -> str:
    """Cancela todos los recordatorios y temporizadores pendientes."""
    n = recordatorios.cancelar_todos()
    return f"Cancelé {n} recordatorio{'s' if n != 1 else ''}." if n else "No tenías recordatorios pendientes."


def _cuando_texto(minutos: float) -> str:
    if minutos < 1:
        seg = max(1, round(minutos * 60))
        return f"en {seg} segundo{'s' if seg != 1 else ''}"
    if minutos < 60:
        m = round(minutos)
        return f"en {m} minuto{'s' if m != 1 else ''}"
    h, m = divmod(round(minutos), 60)
    texto = f"en {h} hora{'s' if h != 1 else ''}"
    return texto + (f" y {m} minuto{'s' if m != 1 else ''}" if m else "")


CLIMA = {0: "despejado", 1: "mayormente despejado", 2: "parcialmente nublado", 3: "nublado", 45: "con niebla",
         48: "con niebla", 51: "con llovizna leve", 53: "con llovizna", 55: "con llovizna fuerte",
         61: "con lluvia leve", 63: "con lluvia", 65: "con lluvia fuerte", 66: "con lluvia helada",
         67: "con lluvia helada", 71: "con nevadas leves", 73: "con nieve", 75: "con nevadas fuertes",
         80: "con chaparrones", 81: "con chaparrones", 82: "con chaparrones fuertes",
         95: "con tormentas", 96: "con tormentas y granizo", 99: "con tormentas y granizo"}


def clima(ciudad: str, dia: str) -> str:
    """Dice el clima de ahora, de hoy o de mañana.

    Args:
        ciudad: La ciudad; "" para usar la configurada en Ajustes.
        dia: "ahora", "hoy" o "mañana".
    """
    import httpx

    ciudad = (ciudad or CIUDAD).strip()
    if not ciudad:
        return "Decime de qué ciudad, o configurá tu ciudad en Ajustes, sección Sistema."
    g = httpx.get("https://geocoding-api.open-meteo.com/v1/search",
                  params={"name": ciudad, "count": 1, "language": "es"}, timeout=10).json()
    if not g.get("results"):
        return f"No encontré la ciudad {ciudad}."
    lugar = g["results"][0]
    datos = httpx.get("https://api.open-meteo.com/v1/forecast", params={
        "latitude": lugar["latitude"], "longitude": lugar["longitude"], "timezone": "auto",
        "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
        "daily": "temperature_2m_max,temperature_2m_min,weather_code,precipitation_probability_max",
        "forecast_days": 2}, timeout=10).json()
    nombre = lugar.get("name", ciudad)
    dia = _normalizar(dia)
    d = datos["daily"]
    if dia.startswith("man"):
        return (f"Mañana en {nombre}: {CLIMA.get(d['weather_code'][1], 'variable')}, mínima de "
                f"{round(d['temperature_2m_min'][1])} y máxima de {round(d['temperature_2m_max'][1])} grados, "
                f"con {d['precipitation_probability_max'][1]} por ciento de probabilidad de lluvia.")
    c = datos["current"]
    texto = (f"En {nombre} hace {round(c['temperature_2m'])} grados, {CLIMA.get(c['weather_code'], 'variable')}"
             f"; la sensación térmica es de {round(c['apparent_temperature'])}.")
    if dia != "ahora":
        texto += (f" Hoy la máxima es de {round(d['temperature_2m_max'][0])} y la mínima de "
                  f"{round(d['temperature_2m_min'][0])}, con {d['precipitation_probability_max'][0]} por ciento "
                  "de probabilidad de lluvia.")
    return texto


def captura_pantalla() -> str:
    """Saca una captura de toda la pantalla, la guarda en Imágenes/Jarvis y la copia
    al portapapeles para pegarla donde quieras."""
    from PIL import ImageGrab

    imagen = ImageGrab.grab(all_screens=True)
    carpeta = (_imagenes or Path.home() / "Pictures") / "Jarvis"
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"Captura_{datetime.datetime.now():%Y-%m-%d_%H-%M-%S}.png"
    imagen.save(ruta)
    copiada = _imagen_al_portapapeles(imagen)
    return "Saqué la captura y la guardé en Imágenes, carpeta Jarvis." + (" También quedó copiada." if copiada else "")


def _imagen_al_portapapeles(imagen) -> bool:
    if os.name != "nt":
        return False
    import ctypes
    import io
    from ctypes import wintypes

    salida = io.BytesIO()
    imagen.convert("RGB").save(salida, "BMP")
    datos = salida.getvalue()[14:]  # sin la cabecera de archivo BMP = formato CF_DIB
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    k.GlobalAlloc.restype = wintypes.HGLOBAL
    k.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalLock.argtypes = [wintypes.HGLOBAL]
    k.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    u.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    u.OpenClipboard.argtypes = [wintypes.HWND]
    h = k.GlobalAlloc(0x0042, len(datos))
    p = k.GlobalLock(h)
    ctypes.memmove(p, datos, len(datos))
    k.GlobalUnlock(h)
    if not u.OpenClipboard(None):
        return False
    try:
        u.EmptyClipboard()
        return bool(u.SetClipboardData(8, h))  # CF_DIB
    finally:
        u.CloseClipboard()


def portapapeles(accion: str, detalle: str) -> str:
    """Hace algo con el texto que copiaste (Ctrl+C).

    Args:
        accion: "leer" (te lo lee), "resumir", "traducir", "explicar",
            "corregir" (corrige ortografía y lo vuelve a copiar) o "responder"
            (responde una pregunta sobre el texto).
        detalle: Para "traducir", el idioma (por ejemplo "inglés"); para
            "responder", la pregunta; si no hace falta, "".
    """
    texto = leer_portapapeles().strip()
    if not texto:
        return "No tenés ningún texto copiado."
    accion = _normalizar(accion)
    if accion.startswith("lee"):
        return texto if len(texto) < 700 else texto[:700] + "… y sigue. ¿Querés que te lo resuma?"
    pedidos = {
        "resumir": ("Resumí este texto en 2 a 4 oraciones habladas, en español, sin markdown.", 500),
        "traducir": (f"Traducí este texto al {detalle or 'español'}. Devolvé SOLO la traducción.", 1500),
        "explicar": ("Explicá este texto de forma simple, en español, en 3 a 5 oraciones habladas, sin markdown.", 600),
        "corregir": ("Corregí ortografía, gramática y puntuación de este texto sin cambiar el estilo. Devolvé SOLO "
                     "el texto corregido.", 1500),
        "responder": (f"Respondé esta pregunta sobre el texto, en español y de forma hablada: {detalle}", 600),
    }
    clave = next((k for k in pedidos if accion.startswith(k[:5])), "resumir")
    sistema, largo = pedidos[clave]
    resultado = _ia(f"Texto:\n{texto[:12000]}", sistema, largo)
    if not resultado:
        return "No pude procesar el texto."
    if clave in ("traducir", "corregir"):
        poner_portapapeles(resultado.strip())
        aviso = " Lo dejé copiado, listo para pegar."
        return (resultado if len(resultado) < 400 else resultado[:400] + "…") + aviso
    return resultado
