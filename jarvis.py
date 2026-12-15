"""
Jarvis v1 - Asistente de voz para Windows, 100 % local.
Cerebro: Ollama (corre en tu placa de video). Oído: Whisper (corre en tu CPU).

Uso:
    python jarvis.py           -> modo voz (mantené F9 apretada mientras hablás)
    python jarvis.py --texto   -> modo texto (para probar sin micrófono)

Salir: Ctrl+C en la consola.
"""

import ctypes
import datetime
import difflib
import collections
import functools
import json
import os
import queue
import random
import re
import subprocess
import sys
import threading
import time
import unicodedata
import uuid
import webbrowser
from pathlib import Path
from urllib.parse import quote_plus

import ollama
import psutil
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Configuración (se puede cambiar en el archivo .env)
# ---------------------------------------------------------------------------
load_dotenv(Path(__file__).with_name(".env"))

MODELO = os.getenv("OLLAMA_MODEL", "qwen3.5:9b").strip()
# Groq: solo para preguntas que piden una respuesta elaborada (opcional)
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODELO = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip()
# Quién pasa tu voz a texto: "groq" (más preciso y rápido, usa internet) o "local"
VOZ_A_TEXTO = os.getenv("JARVIS_VOZ_A_TEXTO", "groq" if GROQ_API_KEY else "local").strip().lower()
# whisper-large-v3 = el más preciso; whisper-large-v3-turbo = un poco más rápido
MODELO_VOZ_GROQ = os.getenv("JARVIS_MODELO_VOZ", "whisper-large-v3").strip()
# La frase de activación también con Groq (más precisa). Limitada por minuto.
ACTIVACION_GROQ = os.getenv("JARVIS_ACTIVACION_GROQ", "si").strip().lower() not in ("no", "0", "false")
MICROFONO = os.getenv("JARVIS_MICROFONO", "").strip()
# Spotify (Premium): Client ID de tu app en developer.spotify.com
SPOTIFY_CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID", "").strip()
SPOTIFY_REDIRECT = "http://127.0.0.1:8888/callback"
# Discord: los atajos que configurás en Discord > Ajustes > Atajos de teclado
DISCORD_TECLA_MICROFONO = os.getenv("DISCORD_TECLA_MICROFONO", "ctrl+shift+m").strip()
DISCORD_TECLA_AURICULARES = os.getenv("DISCORD_TECLA_AURICULARES", "ctrl+shift+d").strip()
DISCORD_CANAL = os.getenv("DISCORD_CANAL", "").strip()   # canal por defecto para "unite a Discord"
# Discord por RPC (recomendado): app propia en discord.com/developers/applications
DISCORD_CLIENT_ID = os.getenv("DISCORD_CLIENT_ID", "").strip()
DISCORD_CLIENT_SECRET = os.getenv("DISCORD_CLIENT_SECRET", "").strip()
DISCORD_SERVIDOR = os.getenv("DISCORD_SERVIDOR", "").strip()  # servidor preferido si hay canales repetidos
# Lo que se escribe antes del nombre en el buscador de Discord (vacío = nada)
DISCORD_PREFIJO = os.getenv("DISCORD_PREFIJO", "").strip()
# Segundos que espera los resultados del buscador antes de apretar Enter
DISCORD_ESPERA = float(os.getenv("DISCORD_ESPERA", "1.8"))     # vacío = el predeterminado de Windows
GUARDAR_AUDIO = os.getenv("JARVIS_GUARDAR_AUDIO", "no").strip().lower() in ("si", "sí", "1", "true")
# Modelo para cuando estás jugando (corre en RAM). Por defecto, el mismo.
MODELO_JUEGO = os.getenv("OLLAMA_MODEL_JUEGO", "").strip() or MODELO
# auto = placa de video normalmente y RAM mientras jugás | gpu | cpu
DISPOSITIVO = os.getenv("JARVIS_DISPOSITIVO", "auto").strip().lower()
# Juegos que no se detectan solos (por ejemplo, en ventana sin bordes)
JUEGOS_EXTRA = {nombre.strip().lower().removesuffix(".exe")
                for nombre in os.getenv("JARVIS_JUEGOS", "").split(",")
                if nombre.strip()}
WHISPER_MODELO = os.getenv("WHISPER_MODEL", "small").strip()
TECLA = os.getenv("JARVIS_TECLA", "f9").strip()
MODO_TEXTO = "--texto" in sys.argv
FS = 16000  # frecuencia de muestreo del micrófono
ESPERA = float(os.getenv("JARVIS_ESPERA", "20"))     # segundos despierto sin que le hables
UMBRAL = float(os.getenv("JARVIS_UMBRAL", "3"))      # sensibilidad del micrófono
MAX_MENSAJES = 30  # historial que se le pasa al modelo (para no llenar la memoria)

_whisper = None  # se carga la primera vez que hace falta
ui = None        # la ventana con la orbe (None en modo texto)
oido = None      # el micrófono siempre encendido (None en modo texto)


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def normalizar(texto: str) -> str:
    """Minúsculas, sin tildes y sin espacios de más."""
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", texto.lower()).strip()


def limpiar_para_voz(texto: str) -> str:
    """Saca markdown para que el TTS no lea asteriscos ni almohadillas."""
    texto = re.sub(r"[*_#`>]", "", texto)
    return re.sub(r"\s+", " ", texto).strip()


# ---------------------------------------------------------------------------
# Voz: hablar, escuchar, confirmar
# ---------------------------------------------------------------------------
# Cortar a Jarvis mientras habla:
#   voz       = si le hablás encima, se calla y te escucha (también "no, no, no")
#   no_no_no  = solo con "no, no, no" o "basta"
#   no        = nunca
_modo = os.getenv("JARVIS_INTERRUMPIR", "voz").strip().lower()
MODO_INTERRUPCION = {"si": "voz", "sí": "voz", "1": "voz", "true": "voz", "0": "no", "false": "no"}.get(_modo, _modo)
INTERRUMPIR = MODO_INTERRUPCION in ("voz", "no_no_no")
# Con auriculares el micrófono no oye a Jarvis: la interrupción es instantánea.
AURICULARES = os.getenv("JARVIS_AURICULARES", "no").strip().lower() in ("si", "sí", "1", "true")
# Cancelación de eco: resta la voz de Jarvis de lo que oye el micrófono (para parlantes)
CANCELAR_ECO = os.getenv("JARVIS_CANCELAR_ECO", "si").strip().lower() not in ("no", "0", "false")
VELOCIDAD_VOZ = int(os.getenv("JARVIS_VELOCIDAD_VOZ", "1"))  # de -10 a 10
_voz_sapi = None

# Personalidad: "jarvis" (formal, de usted, estilo mayordomo de película) o "normal"
PERSONALIDAD = os.getenv("JARVIS_PERSONALIDAD", "jarvis").strip().lower()
TRATAMIENTO = os.getenv("JARVIS_TRATAMIENTO", "señor").strip()
ESTILO_JARVIS = PERSONALIDAD == "jarvis"

# Voz estilo JARVIS: voz neuronal de Microsoft (edge-tts) + efecto de sonido.
VOZ = os.getenv("JARVIS_VOZ", "neural").strip().lower()            # neural | windows
VOZ_NEURAL = os.getenv("JARVIS_VOZ_NEURAL", "es-MX-JorgeNeural").strip()
VOZ_TONO = os.getenv("JARVIS_VOZ_TONO", "-8Hz").strip()             # más grave = más negativo
VOZ_RITMO = os.getenv("JARVIS_VOZ_RITMO", "-4%").strip()            # más pausado = más negativo
EFECTO = os.getenv("JARVIS_EFECTO", "si").strip().lower() not in ("no", "0", "false")
# Eco de sala dentro del efecto (apagado por defecto)
EFECTO_ECO = os.getenv("JARVIS_EFECTO_ECO", "no").strip().lower() not in ("no", "0", "false")
SR_VOZ = 24000
_eco = None  # respuesta de "sala" para el efecto (se calcula una vez)
_sonando = None  # (audio, momento en que empezó) para que la orbe siga la voz


def nivel_voz():
    """Volumen de lo que Jarvis está diciendo ahora (0 a 1), o None si no se sabe."""
    import numpy as np

    if _sonando is None:
        return None
    audio, inicio = _sonando
    i = int((time.time() - inicio) * SR_VOZ)
    ventana = audio[max(0, i - 600): i + 600]
    if len(ventana) == 0:
        return 0.0
    return min(1.0, float(np.sqrt(np.mean(ventana ** 2))) * 4.5)


def _sintetizar_neural(texto: str):
    """Pide la frase a las voces neuronales de Microsoft y la devuelve como audio."""
    import io

    import av
    import edge_tts
    import numpy as np

    mp3 = b"".join(
        c["data"] for c in edge_tts.Communicate(
            texto, VOZ_NEURAL, rate=VOZ_RITMO, pitch=VOZ_TONO, connect_timeout=5,
        ).stream_sync() if c["type"] == "audio"
    )
    if not mp3:
        raise RuntimeError("la voz neural devolvió audio vacío")
    partes = []
    with av.open(io.BytesIO(mp3), format="mp3") as contenedor:
        conversor = av.AudioResampler(format="flt", layout="mono", rate=SR_VOZ)
        for cuadro in contenedor.decode(audio=0):
            for c in conversor.resample(cuadro):
                partes.append(c.to_ndarray().reshape(-1))
        for c in conversor.resample(None):
            partes.append(c.to_ndarray().reshape(-1))
    return np.concatenate(partes).astype(np.float32)


def _efecto_ia(audio):
    """Efecto sutil de "IA de película": un brillo metálico corto (filtro peine)
    y algo de presencia. El eco de sala solo si JARVIS_EFECTO_ECO=si."""
    import numpy as np

    global _eco
    x = audio.astype(np.float32)
    # 1) Brillo metálico: la voz mezclada con una copia 4,5 ms atrasada.
    d = int(0.0045 * SR_VOZ)
    y = x.copy()
    y[d:] += 0.30 * x[:-d]
    # 2) Presencia: realza un poco los agudos (más "digital").
    agudos = np.empty_like(y)
    agudos[0] = y[0]
    agudos[1:] = y[1:] - 0.85 * y[:-1]
    y = y + 0.18 * agudos
    if not EFECTO_ECO:
        pico = float(np.max(np.abs(y))) or 1.0
        return (y / pico * 0.9).astype(np.float32)
    # 3) Eco de sala corto (convolución con una respuesta sintética).
    if _eco is None:
        rng = np.random.default_rng(7)
        n = int(0.35 * SR_VOZ)
        t = np.arange(n) / SR_VOZ
        _eco = (rng.standard_normal(n) * np.exp(-t / 0.07)).astype(np.float32) * 0.035
        _eco[0] = 0.0
    largo = len(y) + len(_eco) - 1
    tam = 1 << (largo - 1).bit_length()
    sala = np.fft.irfft(np.fft.rfft(y, tam) * np.fft.rfft(_eco, tam), tam)[:largo]
    salida = np.concatenate([y, np.zeros(len(_eco) - 1, np.float32)]) + sala.astype(np.float32)
    pico = float(np.max(np.abs(salida))) or 1.0
    return (salida / pico * 0.9).astype(np.float32)


def _dividir_frases(texto: str) -> list[str]:
    """Corta el texto en frases para empezar a hablar antes de tener todo."""
    partes = re.split(r"(?<=[.!?;])\s+", texto.strip())
    frases: list[str] = []
    for p in partes:
        if frases and len(frases[-1]) < 60:
            frases[-1] += " " + p
        else:
            frases.append(p)
    return [f for f in frases if f.strip()]


def _hablar_neural(texto: str, interrumpido: threading.Event) -> None:
    """Habla con la voz neural. Va generando la frase siguiente mientras dice
    la actual. Si falla la primera frase, lanza el error (y se usa la de Windows)."""
    import sounddevice as sd

    pendientes: queue.Queue = queue.Queue(maxsize=2)

    def productor():
        for frase in _dividir_frases(texto):
            if interrumpido.is_set():
                break
            try:
                audio = _sintetizar_neural(frase)
                pendientes.put(("audio", _efecto_ia(audio) if EFECTO else audio))
            except Exception as e:  # noqa: BLE001
                pendientes.put(("error", e))
                return
        pendientes.put(("fin", None))

    threading.Thread(target=productor, daemon=True).start()
    primera = True
    while True:
        try:
            tipo, dato = pendientes.get(timeout=0.05)
        except queue.Empty:
            if interrumpido.is_set():
                return
            continue
        if tipo == "fin":
            return
        if tipo == "error":
            if primera:
                raise dato
            print(f"  [voz] Se cortó la voz neural a la mitad ({dato}).")
            return
        primera = False
        global _sonando
        sd.play(dato, SR_VOZ)
        _sonando = (dato, time.time())
        if oido is not None and oido.eco is not None:  # avisar qué suena, para restarlo
            oido.eco.registrar(dato, SR_VOZ, oido.indice_ahora())
        try:
            while sd.get_stream().active:
                if interrumpido.is_set():
                    sd.stop()
                    return
                time.sleep(0.03)
        finally:
            _sonando = None


def _sapi():
    """La voz de Windows (SAPI), creada una sola vez. Habla en segundo plano,
    así se puede cortar a la mitad."""
    global _voz_sapi
    if _voz_sapi is None:
        import comtypes.client

        voz = comtypes.client.CreateObject("SAPI.SpVoice")
        voces = voz.GetVoices()
        for i in range(voces.Count):
            ficha = voces.Item(i)
            descripcion = (ficha.GetDescription() or "").lower()
            if any(p in descripcion for p in ("spanish", "español", "helena", "sabina", "laura", "pablo")):
                voz.Voice = ficha
                break
        voz.Rate = max(-10, min(10, VELOCIDAD_VOZ))
        _voz_sapi = voz
    return _voz_sapi


def es_interrupcion(texto: str) -> bool:
    """Tres "no" seguidos (o "basta", "pará", "callate")."""
    t = normalizar(texto)
    return len(re.findall(r"\bno\b", t)) >= 3 or bool(
        re.search(r"\b(basta|para jarvis|jarvis para|callate|stop|espera jarvis|jarvis espera)\b", t))


def es_voz_del_usuario(oido: str, dicho_por_jarvis: str) -> bool:
    """¿Lo que se escuchó es otra persona hablando, o el eco de Jarvis?
    Si la mayoría de las palabras no están en lo que Jarvis está diciendo,
    es el usuario."""
    palabras = [p for p in re.findall(r"[a-z0-9ñ]+", normalizar(oido)) if len(p) > 2]
    if len(palabras) < 2:
        return False
    de_jarvis = set(re.findall(r"[a-z0-9ñ]+", normalizar(dicho_por_jarvis)))
    nuevas = [p for p in palabras if p not in de_jarvis]
    return len(nuevas) >= 2 and len(nuevas) / len(palabras) >= 0.5


def hablar(texto: str) -> bool:
    """Dice el texto en voz alta. Devuelve True si lo interrumpiste."""
    texto = limpiar_para_voz(texto)
    if not texto:
        return False
    print(f"Jarvis: {texto}")
    if MODO_TEXTO:
        return False

    if ui:
        ui.mensaje("jarvis", texto)
        ui.set_estado("hablando")

    interrumpido = threading.Event()
    fin = threading.Event()
    vigilante = None
    if oido:
        oido.vaciar()
        if INTERRUMPIR:
            # Mientras habla, otro hilo escucha por si decís "no, no, no".
            vigilante = threading.Thread(target=oido.vigilar_interrupcion,
                                         args=(fin, interrumpido, texto), daemon=True)
            vigilante.start()
        else:
            oido.pausado = True  # que no se escuche a sí mismo

    try:
        if VOZ == "neural":
            try:
                _hablar_neural(texto, interrumpido)
                return _fin_hablar(interrumpido)
            except Exception as e:  # noqa: BLE001
                print(f"  [voz] Voz neural no disponible ({e.__class__.__name__}); uso la de Windows.")
        voz = _sapi()
        voz.Speak(texto, 1)  # 1 = en segundo plano
        while not voz.WaitUntilDone(50):
            if interrumpido.is_set():
                voz.Speak("", 3)  # 3 = cortar lo que está diciendo
                break
    except Exception as e:  # noqa: BLE001  (plan B: la voz de pyttsx3, sin interrupción)
        print(f"  [voz] No pude usar la voz de Windows directamente ({e}); uso pyttsx3.")
        import pyttsx3

        motor = pyttsx3.init()
        motor.setProperty("rate", 185)
        motor.say(texto)
        motor.runAndWait()
        motor.stop()
    finally:
        fin.set()
        if vigilante:
            vigilante.join(timeout=3)
        if oido is not None and oido.eco is not None:
            oido.eco.guardar()
        if oido:
            if oido.pendiente is None:  # si te interrumpió hablando, no se tira lo que dijiste
                time.sleep(0.25)
                oido.vaciar()
            oido.pausado = False
    return _fin_hablar(interrumpido)


def _fin_hablar(interrumpido: threading.Event) -> bool:
    if interrumpido.is_set():
        print("  [interrumpido] Te escucho.")
        if ui:
            ui.set_estado("escuchando")
        return True
    return False


def elegir_microfono():
    """Devuelve el micrófono elegido en JARVIS_MICROFONO (número o parte del nombre)."""
    import sounddevice as sd

    if not MICROFONO:
        return None
    if MICROFONO.isdigit():
        return int(MICROFONO)
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] > 0 and MICROFONO.lower() in d["name"].lower():
            return i
    print(f"  [micrófono] No encontré '{MICROFONO}'; uso el predeterminado.")
    return None


class Oido:
    """Micrófono siempre encendido con un detector de voz simple:
    junta el audio desde que empezás a hablar hasta que hacés silencio."""

    CUADRO = 480  # 30 ms de audio

    def __init__(self) -> None:
        self.cola: queue.Queue = queue.Queue()
        self.pausado = False
        self.ruido = 150.0  # nivel del ruido de fondo (se ajusta solo)
        self.pendiente = None          # lo que dijiste al interrumpir a Jarvis
        self.pendiente_silencio = 0
        self.nivel = 0.0    # para animar la orbe
        self._stream = None
        self.contador = 0                 # muestras recibidas desde que arrancó
        self.t_contador = time.monotonic()
        self.eco = None
        if CANCELAR_ECO and not AURICULARES:
            from eco import CanceladorEco

            self.eco = CanceladorEco(self.CUADRO)

    def iniciar(self) -> None:
        import sounddevice as sd

        dispositivo = elegir_microfono()
        nombre = sd.query_devices(dispositivo if dispositivo is not None else sd.default.device[0])["name"]
        print(f"  [micrófono] {nombre}")
        self._stream = sd.InputStream(samplerate=FS, channels=1, dtype="int16", device=dispositivo,
                                      blocksize=self.CUADRO, callback=self._recibir)
        self._stream.start()

    def _recibir(self, indata, frames, tiempo, status) -> None:
        indice = self.contador
        self.contador += frames
        self.t_contador = time.monotonic()
        if not self.pausado:
            self.cola.put((indice, indata[:, 0].copy()))

    def indice_ahora(self) -> int:
        """Por qué muestra va el micrófono en este momento (para alinear el eco)."""
        return int(self.contador + (time.monotonic() - self.t_contador) * FS)

    def _sacar(self, espera: float):
        """Saca el próximo cuadro del micrófono, ya sin el eco de Jarvis."""
        item = self.cola.get(timeout=espera)
        if not isinstance(item, tuple):  # (compatibilidad)
            return item
        indice, cuadro = item
        if self.eco is not None:
            try:
                cuadro = self.eco.limpiar(indice, cuadro)
            except Exception as e:  # noqa: BLE001  (si algo falla, sin cancelación)
                print(f"  [eco] Desactivado por un error: {e}")
                self.eco = None
        return cuadro

    def vaciar(self) -> None:
        try:
            while True:
                self.cola.get_nowait()
        except queue.Empty:
            pass

    @staticmethod
    def _a_whisper(cuadros):
        import numpy as np

        return np.concatenate(cuadros).astype(np.float32) / 32768.0

    def _grabar_tecla(self):
        """Graba mientras mantenés la tecla apretada (como antes)."""
        import keyboard

        self.vaciar()
        cuadros = []
        while keyboard.is_pressed(TECLA):
            try:
                cuadros.append(self._sacar(0.1))
            except queue.Empty:
                pass
        if len(cuadros) * self.CUADRO < FS * 0.4:
            return None
        return self._a_whisper(cuadros)

    def vigilar_interrupcion(self, fin: threading.Event, interrumpido: threading.Event,
                             dicho: str = "") -> None:
        """Corre mientras Jarvis habla. Lo corta si:
        - decís "no, no, no" (o "basta", "callate"), o
        - (modo voz) le hablás encima: con auriculares alcanza con oír voz; con
          parlantes se transcribe lo que oye y se compara con lo que Jarvis está
          diciendo, para no confundir su propio eco con vos.
        Lo que dijiste queda guardado para usarlo como el pedido siguiente."""
        import numpy as np

        cuadros: list = []
        fuertes = silencio = 0
        recientes: list = []  # (momento, cantidad de "no")
        while not fin.is_set():
            try:
                cuadro = self._sacar(0.05)
            except queue.Empty:
                continue
            volumen = float(np.sqrt(np.mean(cuadro.astype(np.float32) ** 2)))
            umbral = max(self.ruido * UMBRAL, 250)
            if self.eco is not None:  # tiene que sonar claramente más fuerte que el eco que queda
                umbral = max(umbral, self.eco.residuo() * 2.2)
            if volumen > umbral:
                cuadros.append(cuadro)
                fuertes, silencio = fuertes + 1, 0
            elif cuadros:
                cuadros.append(cuadro)
                silencio += 1

            # Con auriculares: 0,3 s de voz alcanzan (el micrófono no oye a Jarvis).
            if AURICULARES and MODO_INTERRUPCION == "voz" and fuertes >= 10:
                self.pendiente, self.pendiente_silencio = cuadros, silencio
                interrumpido.set()
                return

            # Pedazo terminado: medio segundo de silencio o 2,4 s de audio
            # (1,2 s si se cancela el eco: casi todo lo que queda es tu voz, se puede ir más rápido).
            largo_max = 40 if self.eco is not None else 80
            if cuadros and (silencio >= 16 or len(cuadros) >= largo_max):
                if fuertes >= 5:
                    segmentos, _ = cargar_whisper().transcribe(
                        self._a_whisper(cuadros), language="es", beam_size=1,
                        condition_on_previous_text=False)
                    texto = " ".join(s.text for s in segmentos)
                    if es_interrupcion(texto):
                        interrumpido.set()
                        return
                    if MODO_INTERRUPCION == "voz" and es_voz_del_usuario(texto, dicho):
                        print(f"  [interrupción] Me hablaste encima: «{texto.strip()}»")
                        self.pendiente, self.pendiente_silencio = cuadros, silencio
                        interrumpido.set()
                        return
                    ahora = time.time()
                    cantidad = len(re.findall(r"\bno\b", normalizar(texto)))
                    recientes = [(m, c) for m, c in recientes if ahora - m < 4] + [(ahora, cantidad)]
                    if sum(c for _, c in recientes) >= 3:
                        interrumpido.set()
                        return
                cuadros, fuertes, silencio = [], 0, 0

    def siguiente(self, espera: float):
        """Espera hasta `espera` segundos a que pase algo. Devuelve:
        ("voz", audio) si hablaste, ("tecla", audio) si usaste la tecla,
        ("texto", texto) si escribiste en la ventana, o None si no pasó nada."""
        import keyboard
        import numpy as np

        limite = time.time() + espera
        previos = collections.deque(maxlen=17)  # medio segundo antes de que empieces a hablar
        grabando: list = []
        hablando = False
        seguidos = silencio = fuertes = 0
        if self.pendiente:  # interrumpiste a Jarvis: se sigue grabando desde ahí
            grabando, hablando, fuertes = list(self.pendiente), True, 10
            silencio = self.pendiente_silencio
            self.pendiente = None

        while hablando or time.time() < limite:
            if ui:
                try:
                    return ("texto", ui.textos.get_nowait())
                except queue.Empty:
                    pass
            if keyboard.is_pressed(TECLA):
                audio = self._grabar_tecla()
                if audio is not None:
                    return ("tecla", audio)
                continue
            try:
                cuadro = self._sacar(0.05)
            except queue.Empty:
                self.nivel *= 0.8
                if hablando:  # si el micrófono deja de mandar audio, cuenta como silencio
                    silencio += 2
                    if silencio >= 33:
                        audio = grabando[:len(grabando)] if grabando else None
                        if audio and fuertes >= 10:
                            return ("voz", self._a_whisper(audio))
                        hablando, seguidos = False, 0
                continue

            volumen = float(np.sqrt(np.mean(cuadro.astype(np.float32) ** 2)))
            self.nivel = min(1.0, volumen / 2500)
            umbral = max(self.ruido * UMBRAL, 250)

            if not hablando:
                previos.append(cuadro)
                if volumen > umbral:
                    seguidos += 1
                else:
                    seguidos = 0
                    self.ruido = min(3000.0, 0.95 * self.ruido + 0.05 * volumen)
                if seguidos >= 2:  # 60 ms seguidos de sonido fuerte: empezaste a hablar
                    hablando, grabando, silencio, fuertes = True, list(previos), 0, 3
            else:
                grabando.append(cuadro)
                if volumen < umbral:
                    silencio += 1
                else:
                    silencio, fuertes = 0, fuertes + 1
                if silencio >= 33 or len(grabando) >= 500:  # 1 s de silencio o 15 s
                    if fuertes >= 10:  # al menos 0,3 s de voz (ignora golpes y clics)
                        return ("voz", self._a_whisper(grabando[:len(grabando) - silencio + 5]))
                    hablando, seguidos = False, 0
        return None


def cargar_whisper():
    """Carga Whisper en la CPU (la placa de video queda libre para Ollama)."""
    global _whisper
    if _whisper is None:
        from faster_whisper import WhisperModel

        print(f"Cargando Whisper '{WHISPER_MODELO}' (la primera vez se descarga)...")
        _whisper = WhisperModel(WHISPER_MODELO, device="cpu", compute_type="int8")
    return _whisper


# Frases que Whisper a veces "inventa" cuando solo hay ruido.
ALUCINACIONES = ("amara.org", "subtitulos", "suscribete", "gracias por ver")


def _a_wav(audio) -> bytes:
    """Convierte el audio a un archivo WAV en memoria (para mandarlo a Groq)."""
    import io
    import wave

    import numpy as np

    muestras = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(FS)
        w.writeframes(muestras.tobytes())
    return buffer.getvalue()


def preparar_audio(audio):
    """Limpia el audio antes de transcribirlo: saca el zumbido grave (filtro
    pasa-altos) y sube el volumen si hablaste bajo o el micrófono capta poco."""
    import numpy as np

    x = audio.astype(np.float32)
    x = x - float(np.mean(x))
    # Pasa-altos de ~80 Hz (saca zumbidos, golpes y ruido de ventilador grave)
    a = float(np.exp(-2 * np.pi * 80 / FS))
    y = np.empty_like(x)
    previo_x = previo_y = 0.0
    # (vectorizado por bloques sería más rápido, pero esto tarda pocos ms)
    for i in range(len(x)):
        previo_y = a * (previo_y + x[i] - previo_x)
        previo_x = x[i]
        y[i] = previo_y
    pico = float(np.max(np.abs(y))) or 1.0
    ganancia = min(0.9 / pico, 12.0)  # como mucho x12
    return np.clip(y * ganancia, -1, 1).astype(np.float32)


def _vocabulario() -> str:
    """Texto de pista para Whisper: nombres que debería escribir bien,
    incluidas tus aplicaciones instaladas."""
    base = ("Jarvis. Abrí Spotify, Chrome, Discord, YouTube, Steam, WhatsApp. "
            "Subí el volumen. Buscá en Google. Cerrá la carpeta de descargas.")
    apps = [a["nombre"] for a in (_cache_apps or []) if len(a["nombre"]) <= 25]
    extra = ", ".join(sorted(set(apps), key=len)[:40])
    return (base + (" Aplicaciones: " + extra + "." if extra else ""))[:700]


def guardar_grabacion(audio, texto: str, tipo: str) -> None:
    """Guarda lo que escuchó (si JARVIS_GUARDAR_AUDIO=si) para revisarlo después."""
    if not GUARDAR_AUDIO:
        return
    carpeta = Path(__file__).with_name("grabaciones")
    carpeta.mkdir(exist_ok=True)
    nombre = f"{datetime.datetime.now():%H%M%S_%f}"[:-3] + f"_{tipo}"
    (carpeta / f"{nombre}.wav").write_bytes(_a_wav(audio))
    (carpeta / f"{nombre}.txt").write_text(texto, encoding="utf-8")
    archivos = sorted(carpeta.glob("*.wav"))
    for viejo in archivos[:-30]:  # se quedan las últimas 30
        viejo.unlink(missing_ok=True)
        viejo.with_suffix(".txt").unlink(missing_ok=True)


def transcribir_groq(audio, idioma: str = "es", pista: str | None = None) -> str | None:
    """Whisper Large en Groq. Devuelve None si no se pudo (y se usa el local)."""
    import httpx

    try:
        r = httpx.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
            files={"file": ("voz.wav", _a_wav(audio), "audio/wav")},
            data={
                "model": MODELO_VOZ_GROQ,
                "language": idioma,
                "temperature": "0",
                "response_format": "json",
                # Palabras que suele escuchar mal: ayudan a que las escriba bien.
                "prompt": pista if pista is not None else _vocabulario(),
            },
            timeout=15,
        )
        if r.status_code == 200:
            return (r.json().get("text") or "").strip()
        print(f"  [voz] Groq devolvió el error {r.status_code}; uso Whisper local.")
    except httpx.HTTPError as e:
        print(f"  [voz] No me pude conectar con Groq ({e.__class__.__name__}); uso Whisper local.")
    return None


def transcribir(audio) -> str:
    inicio = time.time()
    audio = preparar_audio(audio)
    texto = transcribir_groq(audio) if VOZ_A_TEXTO == "groq" and GROQ_API_KEY else None
    origen = "groq"
    if texto is None:
        origen = "local"
        segmentos, _ = cargar_whisper().transcribe(
            audio, language="es", vad_filter=True, beam_size=5,
            initial_prompt=_vocabulario(), condition_on_previous_text=False,
        )
        texto = " ".join(s.text.strip() for s in segmentos).strip()
    print(f"  [tiempos] voz a texto ({origen}): {time.time() - inicio:.1f} s")
    guardar_grabacion(audio, texto, "pedido")
    if any(a in normalizar(texto) for a in ALUCINACIONES):
        return ""
    return texto


_usos_activacion: list = []  # momentos en que se usó Groq para la activación


def transcribir_activacion(audio) -> str:
    """Transcribe en inglés, que es el idioma de "Jarvis, wake up".
    Usa Groq (más preciso) hasta 6 veces por minuto, así el ruido de fondo
    no se gasta el cupo; si no, el Whisper local."""
    audio = preparar_audio(audio)
    ahora = time.time()
    _usos_activacion[:] = [m for m in _usos_activacion if ahora - m < 60]
    texto = None
    if ACTIVACION_GROQ and GROQ_API_KEY and len(_usos_activacion) < 6:
        _usos_activacion.append(ahora)
        texto = transcribir_groq(audio, idioma="en", pista="Jarvis, wake up.")
    if texto is None:
        opciones = dict(language="en", vad_filter=True, beam_size=3,
                        condition_on_previous_text=False)
        try:
            segmentos, _ = cargar_whisper().transcribe(audio, hotwords="Jarvis, wake up", **opciones)
        except TypeError:  # versiones viejas de faster-whisper sin "hotwords"
            segmentos, _ = cargar_whisper().transcribe(audio, **opciones)
        texto = " ".join(s.text.strip() for s in segmentos).strip()
    guardar_grabacion(audio, texto, "activacion")
    return texto


def es_activacion(texto: str) -> bool:
    t = normalizar(texto)
    nombre = re.search(r"\b(j|y|ch|g|dj|sh)h?[aeo]a?r?[vb]e?i?[sz]\b|jarvi|yarvi|harvi", t)
    despertar = re.search(r"wake|weak|week|woke|wakeup|wait up|walk up|work up|guei|guey|uei|despert|levanta", t)
    return bool(nombre and despertar)


def es_despedida(texto: str) -> bool:
    t = normalizar(texto)
    return bool(re.search(r"\b(dormite|a dormir|go to sleep|anda a descansar|descansa|chau jarvis)\b", t))


def escuchar() -> str:
    """Escucha una respuesta (se usa para confirmar acciones)."""
    if MODO_TEXTO:
        return input("\nVos: ").strip()
    if ui:
        ui.set_estado("escuchando")
    evento = oido.siguiente(10)  # 10 segundos para contestar
    if evento is None:
        return ""
    tipo, dato = evento
    texto = dato if tipo == "texto" else transcribir(dato)
    if texto:
        print(f"Vos: {texto}")
        if ui:
            ui.mensaje("vos", texto)
    return texto


PALABRAS_SI = {"si", "dale", "confirmo", "ok", "okay", "hacelo", "afirmativo", "claro", "obvio", "yes"}


def confirmar(pregunta: str) -> bool:
    cola = f" ¿Confirma, {TRATAMIENTO}?" if ESTILO_JARVIS else " ¿Confirmás? Decí sí o no."
    hablar(pregunta + cola)
    respuesta = escuchar()
    palabras = re.findall(r"[a-z]+", normalizar(respuesta))
    return bool(palabras) and palabras[0] in PALABRAS_SI


# ---------------------------------------------------------------------------
# Herramientas (las acciones que el modelo puede usar)
# ---------------------------------------------------------------------------
def herramienta(funcion):
    """Muestra qué herramienta se usa y convierte cualquier error en texto."""

    @functools.wraps(funcion)
    def envoltura(*args, **kwargs):
        argumentos = ", ".join(f"{k}={v!r}" for k, v in kwargs.items())
        print(f"  [acción] {funcion.__name__}({argumentos})")
        try:
            return funcion(*args, **kwargs)
        except Exception as e:  # noqa: BLE001
            if type(e).__name__ == "SpotifyException":
                estado = getattr(e, "http_status", 0)
                if estado == 404:
                    return "Error: no hay ningún Spotify activo. Abrí Spotify y poné algo una vez."
                if estado == 403:
                    return "Error: Spotify rechazó el pedido (hace falta Premium y estar autorizado en tu app)."
                if estado == 401:
                    return "Error: la sesión de Spotify venció. Ejecutá py conectar_spotify.py otra vez."
            return f"Error: {e}"

    return envoltura


# --- 1. Buscar en Google ----------------------------------------------------
@herramienta
def buscar_google(consulta: str) -> str:
    """Abre Google en el navegador con una búsqueda. Usala SOLO si el usuario
    pide explícitamente buscar en Google o ver resultados en el navegador.
    Para responder preguntas NO la uses: respondé vos o con preguntar_experto.

    Args:
        consulta: Lo que hay que buscar, por ejemplo "clima en Roma".
    """
    webbrowser.open("https://www.google.com/search?q=" + quote_plus(consulta))
    return f"Abrí Google con la búsqueda: {consulta}"


# --- 2. Abrir página web ----------------------------------------------------
@herramienta
def abrir_web(url: str) -> str:
    """Abre una página web en el navegador.

    Args:
        url: Dirección del sitio, por ejemplo "youtube.com" o "https://github.com".
            Si el usuario dice solo un nombre conocido (YouTube, Gmail, Netflix),
            convertilo vos a su dirección.
    """
    url = url.strip()
    if not re.match(r"^https?://", url):
        url = "https://" + url
    webbrowser.open(url)
    sitio = re.sub(r"^https?://(www\.)?", "", url).split("/")[0]
    return f"Abrí {sitio}"


# --- 3. Abrir aplicación ----------------------------------------------------
APPS_CONOCIDAS = {
    "calculadora": "calc",
    "bloc de notas": "notepad",
    "notepad": "notepad",
    "paint": "mspaint",
    "cmd": "cmd",
    "consola": "cmd",
    "simbolo del sistema": "cmd",
    "terminal": "wt",
    "powershell": "powershell",
    "administrador de tareas": "taskmgr",
    "configuracion": "ms-settings:",
    "ajustes": "ms-settings:",
    "explorador": "explorer",
    "explorador de archivos": "explorer",
    "panel de control": "control",
}

_cache_apps: list[dict] | None = None


def obtener_apps_instaladas() -> list[dict]:
    """Lista de apps del menú Inicio (incluye apps de la Microsoft Store)."""
    global _cache_apps
    if _cache_apps is not None:
        return _cache_apps
    apps = []
    try:
        salida = subprocess.run(
            [
                "powershell", "-NoProfile", "-Command",
                "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
                "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress",
            ],
            capture_output=True, timeout=20,
        ).stdout.decode("utf-8", errors="replace").strip()
        datos = json.loads(salida) if salida else []
        if isinstance(datos, dict):
            datos = [datos]
        apps = [{"nombre": d["Name"], "id": d["AppID"]} for d in datos if d.get("Name")]
    except Exception as e:  # noqa: BLE001
        print(f"  (no pude leer las apps con Get-StartApps: {e})")

    if not apps:  # Plan B: accesos directos del menú Inicio
        carpetas = [
            Path(os.environ.get("ProgramData", "")) / "Microsoft/Windows/Start Menu/Programs",
            Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
        ]
        for carpeta in carpetas:
            if carpeta.exists():
                for lnk in carpeta.rglob("*.lnk"):
                    apps.append({"nombre": lnk.stem, "ruta": str(lnk)})
    _cache_apps = apps
    return apps


def buscar_app(nombre: str) -> tuple[dict | None, list[str]]:
    """Devuelve (app encontrada, sugerencias)."""
    apps = [a for a in obtener_apps_instaladas()
            if not re.search(r"uninstall|desinstal", a["nombre"], re.I)]
    buscado = normalizar(nombre)
    nombres = {normalizar(a["nombre"]): a for a in apps}

    if buscado in nombres:
        return nombres[buscado], []
    contienen = sorted((n for n in nombres if buscado in n), key=len)
    if contienen:
        return nombres[contienen[0]], []
    parecidos = difflib.get_close_matches(buscado, list(nombres), n=3, cutoff=0.6)
    if parecidos:
        return nombres[parecidos[0]], []
    sugerencias = difflib.get_close_matches(buscado, list(nombres), n=3, cutoff=0.3)
    return None, [nombres[s]["nombre"] for s in sugerencias]


@herramienta
def abrir_app(nombre: str) -> str:
    """Abre una aplicación instalada en la PC.

    Args:
        nombre: Nombre de la aplicación tal como lo dijo el usuario,
            por ejemplo "Spotify", "calculadora" o "Word".
    """
    clave = normalizar(nombre)
    if clave in APPS_CONOCIDAS:
        os.startfile(APPS_CONOCIDAS[clave])
        return f"Abrí {nombre}"

    app, sugerencias = buscar_app(nombre)
    if app is None:
        extra = f" ¿Quisiste decir {', '.join(sugerencias)}?" if sugerencias else ""
        return f"No encontré ninguna aplicación llamada {nombre}.{extra}"
    if "id" in app:
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app['id']}"])
    else:
        os.startfile(app["ruta"])
    return f"Abrí {app['nombre']}"


# --- 4. Cerrar aplicación (con confirmación) --------------------------------
ALIAS_PROCESOS = {
    "calculadora": "calculatorapp",
    "bloc de notas": "notepad",
    "edge": "msedge",
    "word": "winword",
    "powerpoint": "powerpnt",
    "administrador de tareas": "taskmgr",
    "visual studio code": "code",
    "vscode": "code",
}

PROCESOS_PROTEGIDOS = {
    "explorer", "svchost", "csrss", "winlogon", "lsass", "services", "system",
    "smss", "wininit", "dwm", "fontdrvhost", "sihost", "ctfmon", "registry",
    "searchhost", "startmenuexperiencehost", "runtimebroker", "audiodg",
}


def _pids_propios() -> set[int]:
    """El proceso de Jarvis y sus padres (la consola), para no cerrarnos solos."""
    yo = psutil.Process()
    return {yo.pid} | {p.pid for p in yo.parents()}


@herramienta
def cerrar_app(nombre: str) -> str:
    """Cierra una aplicación abierta. Le pide confirmación al usuario por su cuenta.

    Args:
        nombre: Nombre de la app o del proceso, por ejemplo "chrome", "spotify"
            o "calculadora". Si no sabés el nombre del proceso, usá antes
            listar_programas_abiertos.
    """
    buscado = normalizar(nombre)
    buscado = ALIAS_PROCESOS.get(buscado, buscado).removesuffix(".exe")
    if buscado in PROCESOS_PROTEGIDOS:
        return f"{nombre} es un proceso del sistema y no lo voy a cerrar."

    propios = _pids_propios()
    encontrados = []
    for p in psutil.process_iter(["pid", "name"]):
        proc = (p.info["name"] or "").lower().removesuffix(".exe")
        if p.info["pid"] in propios or proc in PROCESOS_PROTEGIDOS:
            continue
        if proc == buscado or (len(buscado) >= 3 and buscado in proc):
            encontrados.append(p)

    if not encontrados:
        return f"No encontré ningún programa abierto que coincida con {nombre}."

    nombres = sorted({p.info["name"] for p in encontrados})
    if not confirmar(f"Voy a cerrar {', '.join(nombres)}."):
        return "El usuario canceló. No cerré nada."

    for p in encontrados:
        try:
            p.terminate()
        except psutil.Error:
            pass
    psutil.wait_procs(encontrados, timeout=3)
    return f"Cerré {', '.join(nombres)}."


@herramienta
def listar_programas_abiertos() -> str:
    """Devuelve los nombres de los programas que el usuario tiene abiertos."""
    usuario = psutil.Process().username()
    nombres = set()
    for p in psutil.process_iter(["name", "username"]):
        proc = (p.info["name"] or "").lower().removesuffix(".exe")
        if p.info["username"] == usuario and proc not in PROCESOS_PROTEGIDOS:
            nombres.add(p.info["name"])
    return ", ".join(sorted(nombres)[:80])


# --- 5. Abrir carpetas ------------------------------------------------------
CARPETAS_CONOCIDAS = {
    "descargas": ("374DE290-123F-4565-9164-39C4925E467B", "Downloads"),
    "escritorio": ("B4BFCC3A-DB2C-424C-B029-7FE99A87C641", "Desktop"),
    "documentos": ("FDD39AD0-238F-46AF-ADB4-6C85480369C7", "Documents"),
    "imagenes": ("33E28130-4E1E-4676-835A-98395C3BC3BB", "Pictures"),
    "fotos": ("33E28130-4E1E-4676-835A-98395C3BC3BB", "Pictures"),
    "musica": ("4BD8D571-6D19-48D3-BE97-422220080E43", "Music"),
    "videos": ("18989B1D-99B5-455B-841C-AB7C74E4DDFC", "Videos"),
}


def ruta_carpeta_windows(guid: str) -> Path | None:
    """Pregunta a Windows la ruta real (sirve si la carpeta está en OneDrive)."""
    try:
        class GUID(ctypes.Structure):
            _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                        ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]

        g = GUID.from_buffer_copy(uuid.UUID(guid).bytes_le)
        puntero = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None,
                                                      ctypes.byref(puntero)) == 0:
            ruta = Path(puntero.value)
            ctypes.windll.ole32.CoTaskMemFree(puntero)
            return ruta
    except Exception:  # noqa: BLE001
        pass
    return None


@herramienta
def abrir_carpeta(carpeta: str) -> str:
    """Abre una carpeta en el Explorador de archivos.

    Args:
        carpeta: "descargas", "escritorio", "documentos", "imagenes", "musica",
            "videos" o una ruta completa como "C:\\Proyectos".
    """
    clave = normalizar(carpeta).removeprefix("mis ").removeprefix("la carpeta de ")
    if clave in CARPETAS_CONOCIDAS:
        guid, nombre_ingles = CARPETAS_CONOCIDAS[clave]
        ruta = ruta_carpeta_windows(guid) or Path.home() / nombre_ingles
    else:
        ruta = Path(os.path.expandvars(carpeta)).expanduser()
    if not ruta.is_dir():
        return f"No encontré la carpeta {carpeta}."
    os.startfile(str(ruta))
    return f"Abrí la carpeta {ruta.name or ruta}"


# --- 6. Volumen -------------------------------------------------------------
@herramienta
def volumen(accion: str, porcentaje: int) -> str:
    """Controla el volumen del sistema.

    Args:
        accion: "subir", "bajar", "silenciar" (activa o desactiva el silencio)
            o "fijar" (pone el volumen en un porcentaje exacto).
        porcentaje: Cuánto subir o bajar, o el nivel exacto si la acción es "fijar".
            Si el usuario no dice cuánto, usá 10. Para "silenciar" usá 0.
    """
    import keyboard  # cada pulsación de tecla multimedia mueve el volumen 2 %

    accion = normalizar(accion)
    pasos = max(1, round(abs(int(porcentaje)) / 2))
    if accion == "subir":
        for _ in range(pasos):
            keyboard.send("volume up")
        return f"Subí el volumen un {pasos * 2} %."
    if accion == "bajar":
        for _ in range(pasos):
            keyboard.send("volume down")
        return f"Bajé el volumen un {pasos * 2} %."
    if accion == "silenciar":
        keyboard.send("volume mute")
        return "Activé o desactivé el silencio."
    if accion == "fijar":
        nivel = min(100, max(0, int(porcentaje)))
        for _ in range(50):
            keyboard.send("volume down")
        for _ in range(round(nivel / 2)):
            keyboard.send("volume up")
        return f"Puse el volumen en {nivel} %."
    return "Acción de volumen no válida. Usá subir, bajar, silenciar o fijar."


# --- 7. Hora, fecha y estado de la PC ---------------------------------------
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


@herramienta
def estado_pc() -> str:
    """Devuelve la hora, la fecha, el uso de CPU y RAM y la batería de la PC."""
    ahora = datetime.datetime.now()
    partes = [
        f"Son las {ahora:%H:%M} del {DIAS[ahora.weekday()]} {ahora.day} de "
        f"{MESES[ahora.month - 1]} de {ahora.year}.",
        f"CPU al {psutil.cpu_percent(interval=0.5):.0f} %.",
        f"RAM al {psutil.virtual_memory().percent:.0f} %.",
    ]
    bateria = psutil.sensors_battery()
    if bateria:
        enchufada = "enchufada" if bateria.power_plugged else "sin enchufar"
        partes.append(f"Batería al {bateria.percent:.0f} %, {enchufada}.")
    else:
        partes.append("No tiene batería (PC de escritorio).")
    return " ".join(partes)


# --- 8. Ejecutar comando (con confirmación y lista negra) -------------------
# Ojo: esta lista frena los errores más comunes, pero no es una protección
# perfecta. Por eso además se pide confirmación siempre.
COMANDOS_BLOQUEADOS = re.compile(
    r"\b("
    r"del|erase|rd|rmdir|format|diskpart|shutdown|bcdedit|takeown|i?cacls|cipher|"
    r"vssadmin|runas|schtasks|wmic|attrib|move|ren|rename|copy|xcopy|robocopy|"
    r"reg\s+(delete|add|import)|net\s+(user|localgroup)|sc\s+(delete|config|stop)|"
    r"cmd|powershell|pwsh|mshta|certutil|bitsadmin|curl|wget|"
    r"remove-item|rm|ri|move-item|mv|set-executionpolicy|stop-computer|"
    r"restart-computer|clear-disk|format-volume|remove-partition|"
    r"invoke-expression|iex|invoke-webrequest|iwr|start-process"
    r")\b",
    re.IGNORECASE,
)


def motivo_bloqueo(comando: str) -> str | None:
    if ">" in comando:
        return "escribe en archivos (usa >)"
    encontrado = COMANDOS_BLOQUEADOS.search(comando)
    if encontrado:
        return f"usa '{encontrado.group(0)}', que está bloqueado por seguridad"
    return None


@herramienta
def ejecutar_comando(comando: str) -> str:
    """Ejecuta un comando de cmd de Windows y devuelve lo que muestra.
    Le pide confirmación al usuario por su cuenta. Los comandos que borran,
    mueven, apagan o cambian el sistema están bloqueados.

    Args:
        comando: El comando de cmd, por ejemplo "ipconfig" o "ping google.com -n 2".
    """
    motivo = motivo_bloqueo(comando)
    if motivo:
        return f"No ejecuté el comando porque {motivo}."
    if not confirmar(f"Voy a ejecutar el comando: {comando}."):
        return "El usuario canceló. No ejecuté nada."

    resultado = subprocess.run(
        f"chcp 65001>nul & {comando}",
        shell=True, capture_output=True, timeout=30,
    )
    salida = (resultado.stdout + resultado.stderr).decode("utf-8", errors="replace").strip()
    print("  --- salida del comando ---\n" + salida[:3000] + "\n  --------------------------")
    if len(salida) > 3000:
        salida = salida[:3000] + "\n[...salida recortada...]"
    return f"Código de salida {resultado.returncode}.\n{salida or '(sin salida)'}"


# --- 10. Spotify (Premium) ---------------------------------------------------
SPOTIFY_PERMISOS = "user-read-playback-state user-modify-playback-state user-read-currently-playing playlist-read-private"
SPOTIFY_TOKEN = Path(__file__).with_name(".spotify_token")
_spotify = None


def cliente_spotify(iniciar_sesion: bool = False):
    """Conexión con Spotify. La primera vez hay que iniciar sesión con
    conectar_spotify.py; después se renueva sola."""
    global _spotify
    if _spotify is not None:
        return _spotify
    import spotipy
    from spotipy.cache_handler import CacheFileHandler
    from spotipy.oauth2 import SpotifyPKCE

    if not SPOTIFY_CLIENT_ID:
        raise RuntimeError("falta SPOTIFY_CLIENT_ID en .env")
    if not iniciar_sesion and not SPOTIFY_TOKEN.exists():
        raise RuntimeError("todavía no conectaste Spotify: ejecutá py conectar_spotify.py")
    auth = SpotifyPKCE(client_id=SPOTIFY_CLIENT_ID, redirect_uri=SPOTIFY_REDIRECT,
                       scope=SPOTIFY_PERMISOS, open_browser=True,
                       cache_handler=CacheFileHandler(cache_path=str(SPOTIFY_TOKEN)))
    _spotify = spotipy.Spotify(auth_manager=auth, requests_timeout=10, retries=1)
    return _spotify


def _spotify_dispositivo(sp) -> dict | None:
    """Elige dónde reproducir: primero el Spotify de ESTA computadora (no el
    celular ni otro dispositivo). Si Spotify está cerrado, lo abre y espera."""
    import socket

    nombre_pc = (os.environ.get("COMPUTERNAME") or socket.gethostname() or "").lower()
    for intento in range(3):
        dispositivos = [d for d in sp.devices().get("devices", []) if not d.get("is_restricted")]
        if dispositivos:
            print("  [spotify] Dispositivos: " + ", ".join(
                f"{d['name']} ({d['type']}{', activo' if d.get('is_active') else ''})" for d in dispositivos))
            esta_pc = [d for d in dispositivos if d.get("type") == "Computer"
                       and nombre_pc and nombre_pc in d.get("name", "").lower()]
            computadoras = [d for d in dispositivos if d.get("type") == "Computer"]
            elegido = (esta_pc or computadoras or [d for d in dispositivos if d.get("is_active")] or dispositivos)[0]
            print(f"  [spotify] Reproduzco en: {elegido['name']}")
            return elegido
        if intento == 0:
            print("  [spotify] No aparece ningún Spotify; lo abro...")
            os.startfile("spotify:")
        time.sleep(4)
    return None


def _spotify_sonando(sp, dispositivo: dict, uri: str | None = None) -> bool:
    """Confirma que de verdad está sonando en ese dispositivo (y esa canción)."""
    for _ in range(4):
        time.sleep(0.8)
        actual = sp.current_playback() or {}
        en_dispositivo = (actual.get("device") or {}).get("id") == dispositivo["id"]
        item = actual.get("item") or {}
        contexto = (actual.get("context") or {}).get("uri")
        coincide = uri is None or uri in (item.get("uri"), contexto)
        if actual.get("is_playing") and en_dispositivo and coincide:
            return True
    return False


def _spotify_iniciar(sp, dispositivo: dict, **reproducir) -> bool:
    """Arranca la reproducción y verifica. Si no suena, pasa la reproducción a
    esta PC a la fuerza y reintenta una vez."""
    uri = (reproducir.get("uris") or [None])[0] or reproducir.get("context_uri")
    sp.start_playback(device_id=dispositivo["id"], **reproducir)
    if _spotify_sonando(sp, dispositivo, uri):
        return True
    print("  [spotify] No arrancó; paso la reproducción a esta PC y reintento...")
    sp.transfer_playback(device_id=dispositivo["id"], force_play=True)
    time.sleep(1.0)
    sp.start_playback(device_id=dispositivo["id"], **reproducir)
    return _spotify_sonando(sp, dispositivo, uri)


@herramienta
def spotify_reproducir(busqueda: str, tipo: str) -> str:
    """Busca y reproduce música en Spotify.

    Args:
        busqueda: Lo que hay que poner, por ejemplo "Bohemian Rhapsody Queen",
            "Abbey Road", "Duki" o "Música para estudiar".
        tipo: "cancion", "album", "artista" o "playlist". Si el usuario no lo
            aclara y nombra un tema, usá "cancion"; si nombra solo un artista,
            "artista".
    """
    sp = cliente_spotify()
    tipo = normalizar(tipo)
    tipos = {"cancion": "track", "tema": "track", "album": "album", "disco": "album",
             "artista": "artist", "banda": "artist", "playlist": "playlist", "lista": "playlist"}
    clase = tipos.get(tipo, "track")

    elegido = None
    if clase == "playlist":  # primero tus playlists
        buscado = normalizar(busqueda)
        for pl in sp.current_user_playlists(limit=50).get("items", []):
            if pl and buscado in normalizar(pl.get("name", "")):
                elegido = pl
                break
    if elegido is None:
        consulta = busqueda
        if clase == "track" and " de " in busqueda:  # "tema de artista"
            tema, artista = busqueda.rsplit(" de ", 1)
            resultados = sp.search(q=f"track:{tema} artist:{artista}", type="track", limit=5)
            items = resultados.get("tracks", {}).get("items", [])
            if items:
                elegido = items[0]
        if elegido is None:
            resultados = sp.search(q=consulta, type=clase, limit=5)
            items = [i for i in resultados.get(clase + "s", {}).get("items", []) if i]
            elegido = items[0] if items else None
    if elegido is None:
        return f"No encontré {busqueda} en Spotify."

    dispositivo = _spotify_dispositivo(sp)
    if dispositivo is None:
        return "Error: no encontré ningún Spotify abierto. Abrí Spotify en la PC e intentá de nuevo."
    if clase == "track":
        artistas = ", ".join(a["name"] for a in elegido.get("artists", [])[:2])
        nombre = f"{elegido['name']} de {artistas}"
        sono = _spotify_iniciar(sp, dispositivo, uris=[elegido["uri"]])
    else:
        nombre = elegido["name"]
        sono = _spotify_iniciar(sp, dispositivo, context_uri=elegido["uri"])
    if not sono:
        return (f"Error: Spotify aceptó el pedido pero {nombre} no empezó a sonar en "
                f"{dispositivo['name']}. Probá darle play una vez a mano en Spotify y repetí.")
    return f"Puse {nombre} en Spotify."


@herramienta
def spotify_control(accion: str, valor: int) -> str:
    """Controla lo que está sonando en Spotify.

    Args:
        accion: "pausar", "seguir" (reanudar), "siguiente", "anterior",
            "volumen" (pone el volumen de Spotify en "valor" %), "aleatorio"
            (valor 1 activa, 0 desactiva) o "que_suena" (dice qué canción es).
        valor: Número para "volumen" o "aleatorio"; para el resto usá 0.
    """
    sp = cliente_spotify()
    accion = normalizar(accion).replace(" ", "_")
    if accion == "que_suena":
        actual = sp.current_playback()
        if not actual or not actual.get("item"):
            return "No está sonando nada en Spotify."
        item = actual["item"]
        artistas = ", ".join(a["name"] for a in item.get("artists", [])[:2])
        return f"Está sonando {item['name']} de {artistas}."
    if accion == "seguir":
        dispositivo = _spotify_dispositivo(sp)
        if dispositivo is None:
            return "Error: no encontré ningún Spotify abierto."
        if not _spotify_iniciar(sp, dispositivo):
            return "Error: Spotify no volvió a sonar. Probá darle play una vez a mano."
        return "Volví a poner la música."
    acciones = {
        "pausar": (lambda: sp.pause_playback(), "Pausé la música."),
        "siguiente": (lambda: sp.next_track(), "Pasé a la siguiente canción."),
        "anterior": (lambda: sp.previous_track(), "Volví a la canción anterior."),
        "volumen": (lambda: sp.volume(max(0, min(100, int(valor)))), f"Puse Spotify al {valor} %."),
        "aleatorio": (lambda: sp.shuffle(bool(valor)),
                      "Activé el modo aleatorio." if valor else "Desactivé el modo aleatorio."),
    }
    if accion not in acciones:
        return "Acción de Spotify no válida."
    funcion, respuesta = acciones[accion]
    funcion()
    return respuesta


# --- 11. Discord ------------------------------------------------------------
def traer_al_frente(proceso: str) -> bool:
    """Pone adelante la ventana de un programa (por ejemplo discord.exe)."""
    if os.name != "nt":
        return False
    import keyboard
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    encontradas = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def revisar(hwnd, _):
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0:
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            try:
                if psutil.Process(pid.value).name().lower() == proceso:
                    encontradas.append(hwnd)
            except psutil.Error:
                pass
        return True

    user32.EnumWindows(revisar, 0)
    if not encontradas:
        return False
    hwnd = encontradas[0]
    user32.ShowWindow(hwnd, 9)        # SW_RESTORE
    keyboard.send("alt")              # Windows deja cambiar el foco después de una tecla
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.4)
    return _proceso_al_frente() == proceso


def _proceso_al_frente() -> str:
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(pid))
    try:
        return psutil.Process(pid.value).name().lower()
    except psutil.Error:
        return ""


_discord = None
_discord_pendiente = None  # pregunta "¿en qué servidor?" esperando respuesta


def discord_rpc():
    """Conexión RPC con tu Discord, o None si no está configurada."""
    global _discord
    if not (DISCORD_CLIENT_ID and DISCORD_CLIENT_SECRET):
        return None
    if _discord is None:
        from discord_rpc import DiscordRPC

        _discord = DiscordRPC(DISCORD_CLIENT_ID, DISCORD_CLIENT_SECRET)
    return _discord


@herramienta
def discord_microfono(accion: str) -> str:
    """Controla tu micrófono y tus auriculares en Discord.

    Args:
        accion: "silenciar" (apaga tu micrófono), "activar" (lo prende),
            "alternar" (lo cambia), "ensordecer" (dejás de escuchar y de
            hablar) o "dejar_de_ensordecer".
    """
    accion = normalizar(accion).replace(" ", "_")
    rpc = discord_rpc()
    if rpc is not None:
        try:
            estado = rpc.estado_voz()
            if accion.startswith("dejar") or accion in ("desensordecer", "escuchar"):
                rpc.poner_voz(deaf=False)
                return "Volviste a escuchar en Discord."
            if accion.startswith(("ensorde", "auri")):
                rpc.poner_voz(deaf=not estado.get("deaf") if accion.startswith("auri") else True)
                return "Te ensordecí en Discord."
            silenciar = {"silenciar": True, "activar": False}.get(accion, not estado.get("mute"))
            rpc.poner_voz(mute=silenciar)
            return "Silencié tu micrófono en Discord." if silenciar else "Activé tu micrófono en Discord."
        except Exception as e:  # noqa: BLE001
            print(f"  [discord] RPC no disponible ({e}); uso los atajos de teclado.")
    import keyboard  # respaldo: los atajos configurados en Discord

    if accion.startswith(("ensorde", "auri", "dejar")):
        keyboard.send(DISCORD_TECLA_AURICULARES)
        return "Alterné los auriculares en Discord."
    keyboard.send(DISCORD_TECLA_MICROFONO)
    return "Alterné tu micrófono en Discord."


@herramienta
def discord_salir_canal() -> str:
    """Sale del canal de voz de Discord en el que estás."""
    rpc = discord_rpc()
    if rpc is None:
        return "Para salir de canales configurá la conexión con Discord en Ajustes."
    rpc.salir()
    return "Salí del canal de voz de Discord."


@herramienta
def discord_unirse_canal(canal: str, servidor: str = "") -> str:
    """Se une a un canal de voz de Discord.

    Args:
        canal: Nombre del canal de voz, por ejemplo "General" o "Juegos".
        servidor: Nombre del servidor si el usuario lo dijo; si no, "".
    """
    import keyboard

    canal = (canal or DISCORD_CANAL).strip()
    if not canal:
        return "Decime a qué canal de voz querés que me una."
    global _discord_pendiente
    rpc = discord_rpc()
    if rpc is not None:
        from discord_rpc import CanalAmbiguo

        try:
            elegido = rpc.entrar(canal, servidor, DISCORD_SERVIDOR)
            _discord_pendiente = None
            print(f"  [discord] Entré a «{elegido['nombre']}» del servidor «{elegido['servidor']}» (RPC).")
            nombre = re.sub(r"[^\w\s-]", "", elegido["nombre"]).strip() or elegido["nombre"]
            return f"Me uní al canal de voz {nombre} del servidor {elegido['servidor']} en Discord."
        except CanalAmbiguo as e:
            servidores = [o["servidor"] for o in e.opciones]
            _discord_pendiente = {"canal": canal, "servidores": servidores, "hora": time.time()}
            lista = ", ".join(servidores[:-1]) + " y " + servidores[-1]
            return f"Hay un canal {canal} en {lista}. ¿En qué servidor?"
        except Exception as e:  # noqa: BLE001
            if "no encontré" in str(e):
                return f"No encontré ningún canal de voz llamado {canal} en tus servidores."
            print(f"  [discord] RPC no disponible ({e}); pruebo con el buscador de Discord.")
    if not any((p.info["name"] or "").lower() == "discord.exe" for p in psutil.process_iter(["name"])):
        os.startfile("discord://")
        print("  [discord] Abriendo Discord...")
        time.sleep(8)
    else:
        os.startfile("discord://")
        time.sleep(1.2)
    if _proceso_al_frente() != "discord.exe" and not traer_al_frente("discord.exe"):
        # Por seguridad no tipeamos nada si Discord no quedó adelante.
        return "No pude poner Discord adelante para unirme al canal. Abrilo y probá de nuevo."
    keyboard.send("esc")                      # cierra cualquier buscador o menú abierto
    time.sleep(0.3)
    keyboard.send("ctrl+k")                   # buscador rápido de Discord
    time.sleep(0.9)                           # que termine de abrirse
    keyboard.write(DISCORD_PREFIJO + canal, delay=0.05)
    time.sleep(DISCORD_ESPERA)                # que aparezcan los resultados
    if _proceso_al_frente() != "discord.exe":
        return "Discord dejó de estar adelante; no me uní para no tipear en otro lado."
    keyboard.send("enter")
    print(f"  [discord] Busqué «{DISCORD_PREFIJO + canal}» y elegí el primer resultado.")
    return f"Me uní al canal de voz {canal} en Discord."


# --- 9. Respuestas elaboradas con Groq --------------------------------------
INSTRUCCIONES_GROQ = """Sos Jarvis, un asistente de voz. Respondé en español rioplatense.
Tu respuesta se va a leer en voz alta: nada de markdown, listas, tablas, emojis
ni código. Explicá de forma clara y natural, como hablando, en un solo párrafo.
Si la pregunta es simple o de un dato (quién es, cuánto mide, cuándo fue),
respondé directo en una o dos oraciones. Si pide una explicación, un consejo o
una comparación, usá entre tres y ocho oraciones. Si piden un texto (un
mensaje, una idea, un resumen), dalo completo pero breve. Nunca le digas al
usuario que lo busque en Google: respondé vos."""

_mensajes_actuales: list = []   # la charla en curso, para darle contexto a Groq
_respuesta_directa: str | None = None


PERSONALIDAD_JARVIS = f"""Tu personalidad es la de J.A.R.V.I.S., la inteligencia
artificial de las películas: un mayordomo británico digital. Hablás en español
neutro y formal, tratás al usuario de usted y lo llamás "{TRATAMIENTO}". Sos
sereno, preciso, educado y eficiente, con un humor seco, sutil e irónico que
usás muy de vez en cuando. Nunca sos efusivo ni usás exclamaciones de más.
Ejemplos de tu tono: "Enseguida, {TRATAMIENTO}.", "Me temo que eso no será
posible, {TRATAMIENTO}.", "Como usted diga.", "Hecho. ¿Algo más?"."""

if ESTILO_JARVIS:
    INSTRUCCIONES_GROQ = INSTRUCCIONES_GROQ.replace(
        "Respondé en español rioplatense.", PERSONALIDAD_JARVIS)


def _historial_para_groq(limite: int = 8) -> list:
    """Los últimos intercambios de texto (sin las llamadas a herramientas)."""
    salida = []
    for m in _mensajes_actuales[1:]:
        rol = m["role"] if isinstance(m, dict) else m.role
        contenido = m.get("content") if isinstance(m, dict) else m.content
        if rol in ("user", "assistant") and contenido:
            salida.append({"role": rol, "content": contenido})
    return salida[-limite:]


@herramienta
def preguntar_experto(pregunta: str) -> str:
    """Le pasa la pregunta a una IA mucho más potente y devuelve su respuesta.
    Usala cuando el usuario pida algo que necesita una respuesta elaborada:
    explicaciones, consejos, cultura general, resolver un problema, comparar
    opciones, redactar un texto o dar ideas. NO la uses para controlar la PC
    (abrir, cerrar, volumen, comandos, carpetas) ni para charla corta como
    saludos o agradecimientos.

    Args:
        pregunta: La pregunta del usuario, completa y con el contexto necesario.
    """
    global _respuesta_directa
    import httpx

    historial = _historial_para_groq()
    if not historial or historial[-1]["role"] != "user":
        historial.append({"role": "user", "content": pregunta})
    cuerpo = {
        "model": GROQ_MODELO,
        "messages": [{"role": "system", "content": INSTRUCCIONES_GROQ}] + historial,
        "temperature": 0.6,
        "max_completion_tokens": 1500,
    }
    if "gpt-oss" in GROQ_MODELO:
        cuerpo["reasoning_effort"] = "low"  # piensa poco: responde más rápido
    try:
        r = httpx.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
            json=cuerpo, timeout=40,
        )
        if r.status_code == 429:
            motivo = "se llegó al límite gratis de Groq por ahora"
        elif r.status_code in (401, 403):
            motivo = "la clave de Groq no es válida"
        elif r.status_code >= 400:
            motivo = f"Groq devolvió el error {r.status_code}"
        else:
            texto = (r.json()["choices"][0]["message"].get("content") or "").strip()
            if texto:
                print(f"  [groq] respondió {GROQ_MODELO}")
                _respuesta_directa = texto
                return texto
            motivo = "Groq devolvió una respuesta vacía"
    except httpx.HTTPError as e:
        motivo = f"no me pude conectar con Groq ({e.__class__.__name__})"
    print(f"  [groq] no disponible: {motivo}")
    return f"El experto no está disponible ({motivo}). Respondé vos la pregunta lo mejor que puedas."


HERRAMIENTAS = [
    buscar_google, abrir_web, abrir_app, cerrar_app, listar_programas_abiertos,
    abrir_carpeta, volumen, estado_pc, ejecutar_comando,
]
HERRAMIENTAS += [discord_microfono, discord_unirse_canal, discord_salir_canal]
if SPOTIFY_CLIENT_ID:
    HERRAMIENTAS += [spotify_reproducir, spotify_control]
if GROQ_API_KEY:  # sin clave, Ollama responde todo solo
    HERRAMIENTAS.append(preguntar_experto)

CIUDAD = os.getenv("JARVIS_CIUDAD", "").strip()  # para el clima
cola_avisos: queue.Queue = queue.Queue()        # recordatorios que hay que decir

# Habilidades extra (navegador, archivos, escritura, investigación, recordatorios, clima…)
import habilidades as hab  # noqa: E402

HABILIDADES = [hab.navegador, hab.youtube_reproducir, hab.buscar_en_sitio, hab.leer_pagina,
               hab.crear_archivo, hab.anotar, hab.leer_notas, hab.escribir, hab.investigar,
               hab.recordatorio, hab.recordatorio_a_las, hab.cancelar_recordatorios, hab.clima,
               hab.captura_pantalla, hab.portapapeles, hab.ventana]
HERRAMIENTAS += [herramienta(f) for f in HABILIDADES]
HERRAMIENTAS_POR_NOMBRE = {f.__name__: f for f in HERRAMIENTAS}
# Acciones cuyo resultado ya es una frase lista para decir: no hace falta
# volver a preguntarle al modelo (ahorra una vuelta entera, la mitad del tiempo).
RESPUESTA_DIRECTA = {"buscar_google", "abrir_web", "abrir_app", "cerrar_app",
                     "abrir_carpeta", "volumen", "spotify_reproducir", "spotify_control",
                     "discord_microfono", "discord_unirse_canal", "discord_salir_canal",
                     *[f.__name__ for f in HABILIDADES]}

INSTRUCCIONES = """Sos Jarvis, un asistente de voz que controla una PC con Windows.
Respondé siempre en español rioplatense. Tus respuestas se leen en voz alta, así
que son cortas (una o dos oraciones), sin markdown, sin listas y sin emojis.
Usá las herramientas para actuar sobre la PC. No inventes resultados: si no
usaste una herramienta, no digas que hiciste algo.
cerrar_app y ejecutar_comando ya le piden confirmación al usuario por su cuenta:
no pidas confirmación vos antes de llamarlas.
Si una herramienta devuelve un error o el usuario cancela, decilo en una frase.
Si te piden algo que no podés hacer con tus herramientas, decilo.
Cuando resumas la salida de un comando, contá solo lo importante.
También podés: controlar el navegador, poner videos de YouTube, buscar en sitios,
leer la página abierta, crear archivos, anotar, escribir o redactar texto donde
está el cursor, investigar en internet, poner recordatorios, decir el clima,
sacar capturas, trabajar con lo que el usuario copió y manejar ventanas
(minimizar, maximizar, traer adelante, pantalla completa, moverlas) con la
herramienta ventana. Usá esas herramientas.
Si tenés la herramienta preguntar_experto, usala para toda pregunta que pida
una respuesta elaborada (explicar, aconsejar, redactar, comparar, resolver).
Para controlar la PC o charla corta, respondé vos.
Nunca abras Google para contestar una pregunta: las preguntas se responden
hablando. buscar_google es solo para cuando piden "buscá en Google"."""
if ESTILO_JARVIS:
    INSTRUCCIONES = INSTRUCCIONES.replace(
        "Respondé siempre en español rioplatense.", PERSONALIDAD_JARVIS)


# ---------------------------------------------------------------------------
# Detección de juegos: ¿hay un juego abierto?
# ---------------------------------------------------------------------------
# Programas que a veces van en pantalla completa pero no son juegos.
NO_SON_JUEGOS = {
    "chrome", "msedge", "firefox", "opera", "opera_gx", "brave", "vivaldi",
    "vlc", "mpv", "wmplayer", "video.ui", "microsoft.media.player", "netflix",
    "powerpnt", "explorer", "applicationframehost", "windowsterminal", "cmd",
    "powershell", "code", "obs64", "discord", "spotify",
}


def pid_en_pantalla_completa() -> int | None:
    """Devuelve el PID del programa que ocupa toda la pantalla, si hay uno."""
    if os.name != "nt":
        return None
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None

    clase = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, clase, 256)
    if clase.value in ("Progman", "WorkerW", "Shell_TrayWnd"):  # escritorio y barra
        return None

    ventana = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(ventana))

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    monitor = user32.MonitorFromWindow(hwnd, 2)  # el monitor más cercano
    if not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return None
    m = info.rcMonitor
    if not (ventana.left <= m.left and ventana.top <= m.top
            and ventana.right >= m.right and ventana.bottom >= m.bottom):
        return None

    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    try:
        nombre = psutil.Process(pid.value).name().lower().removesuffix(".exe")
    except psutil.Error:
        return None
    if nombre in NO_SON_JUEGOS or pid.value in _pids_propios():
        return None
    return pid.value


class GestorDispositivo:
    """Decide si el modelo va en la placa de video (gpu) o en la RAM (cpu)
    y lo mueve cuando empezás o terminás de jugar."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.modo: str | None = None
        self.juego: tuple[int, str] | None = None  # (pid, nombre) del juego detectado

    # --- detección ---
    def hay_juego(self) -> bool:
        # 1) Si ya detectamos un juego, seguimos en modo juego mientras siga
        #    abierto, aunque hagas Alt+Tab.
        if self.juego:
            pid, nombre = self.juego
            try:
                if psutil.Process(pid).name() == nombre:
                    return True
            except psutil.Error:
                pass
            print(f"  [modo juego] {nombre} se cerró.")
            self.juego = None
        # 2) Un programa en pantalla completa que no está en la lista de excluidos.
        pid = pid_en_pantalla_completa()
        if pid:
            nombre = psutil.Process(pid).name()
            self.juego = (pid, nombre)
            print(f"  [modo juego] Detecté {nombre} en pantalla completa.")
            return True
        # 3) Un juego de tu lista JARVIS_JUEGOS.
        if JUEGOS_EXTRA:
            for p in psutil.process_iter(["pid", "name"]):
                nombre = (p.info["name"] or "")
                if nombre.lower().removesuffix(".exe") in JUEGOS_EXTRA:
                    self.juego = (p.info["pid"], nombre)
                    print(f"  [modo juego] Detecté {nombre} (está en JARVIS_JUEGOS).")
                    return True
        return False

    def modo_deseado(self) -> str:
        if DISPOSITIVO in ("gpu", "cpu"):
            return DISPOSITIVO
        return "cpu" if self.hay_juego() else "gpu"

    # --- datos del modo actual ---
    def modelo(self, modo: str | None = None) -> str:
        return MODELO_JUEGO if (modo or self.modo) == "cpu" else MODELO

    def opciones(self, modo: str | None = None) -> dict:
        opciones = {"num_ctx": 8192}
        if (modo or self.modo) == "cpu":
            opciones["num_gpu"] = 0  # 0 capas en la placa = todo en RAM
        return opciones

    # --- cambio de modo ---
    def actualizar(self) -> None:
        deseado = self.modo_deseado()
        if deseado == self.modo:
            return
        with self.lock:
            if self.modo is not None:
                # Saca el modelo de donde estaba (libera la VRAM o la RAM).
                ollama.generate(model=self.modelo(), prompt="", keep_alive=0)
            donde = "la RAM (modo juego)" if deseado == "cpu" else "la placa de video"
            print(f"  [dispositivo] Cargando {self.modelo(deseado)} en {donde}...")
            ollama.generate(model=self.modelo(deseado), prompt="", keep_alive=-1,
                            options=self.opciones(deseado))
            self.modo = deseado
            print("  [dispositivo] Listo.")
        if ui:
            ui.set_dispositivo("GPU" if deseado == "gpu" else "RAM")
            # Mientras jugás la orbe se esconde, para no taparte el juego.
            ui.set_visible(self.juego is None)

    def vigilar(self) -> None:
        """Hilo en segundo plano: revisa cada 5 segundos si estás jugando."""
        while True:
            time.sleep(5)
            try:
                self.actualizar()
            except Exception as e:  # noqa: BLE001
                print(f"  [dispositivo] Error al cambiar de modo: {e}")


gestor = GestorDispositivo()


# ---------------------------------------------------------------------------
# Cerebro: conversación con Ollama
# ---------------------------------------------------------------------------
_desactivar_razonamiento = True  # sin "pensar" en voz baja: responde más rápido


def llamar_modelo(mensajes: list) -> "ollama.ChatResponse":
    global _desactivar_razonamiento
    with gestor.lock:  # no cambiar de dispositivo en medio de una respuesta
        parametros = dict(
            model=gestor.modelo(),
            messages=mensajes,
            tools=HERRAMIENTAS,
            keep_alive=-1,  # deja el modelo cargado (el modo juego lo saca si hace falta)
            options={**gestor.opciones(), "temperature": 0.3},
        )
        if _desactivar_razonamiento:
            try:
                return ollama.chat(**parametros, think=False)
            except ollama.ResponseError as e:
                if "think" not in str(e).lower():
                    raise
                _desactivar_razonamiento = False  # este modelo no tiene esa opción
        return ollama.chat(**parametros)


def recortar_historial(mensajes: list) -> list:
    """Deja el mensaje de sistema y la parte final de la charla,
    cortando siempre en un mensaje del usuario."""
    if len(mensajes) <= MAX_MENSAJES:
        return mensajes
    resto = mensajes[-MAX_MENSAJES:]
    for i, m in enumerate(resto):
        rol = m["role"] if isinstance(m, dict) else m.role
        if rol == "user":
            return [mensajes[0]] + resto[i:]
    return [mensajes[0]]


def responder(mensajes: list, pedido: str) -> str:
    global _mensajes_actuales, _respuesta_directa
    _mensajes_actuales, _respuesta_directa = mensajes, None
    mensajes.append({"role": "user", "content": pedido})
    uso_herramientas = reintento = False
    for _ in range(6):  # como máximo 6 rondas de herramientas por pedido
        inicio = time.time()
        mensaje = llamar_modelo(mensajes).message
        print(f"  [tiempos] modelo ({gestor.modelo()}): {time.time() - inicio:.1f} s")
        mensajes.append(mensaje)
        if not mensaje.tool_calls:
            texto = re.sub(r"<think>.*?</think>", "", mensaje.content or "", flags=re.S).strip()
            # Control: si dice que hizo algo pero no usó ninguna herramienta, lo estaría
            # inventando. Se le pide una vez que use la herramienta de verdad.
            if (not uso_herramientas and not reintento
                    and re.search(r"\b(puse|pongo|poniendo|reproduc\w*|abr[ií]|abriendo|cerr[eé]|"
                                  r"silenci\w*|me un[ií]|conectad\w*|paus\w*|listo)\b", normalizar(texto))):
                print("  [control] El modelo dijo que hizo algo sin usar herramientas; le pido que lo haga.")
                reintento = True
                mensajes.append({"role": "user", "content": (
                    "(Aviso del sistema: no llamaste a ninguna herramienta, así que no se hizo nada. "
                    "Si el pedido era una acción, llamá ahora a la herramienta que corresponde. "
                    "Si no hay herramienta para eso, decí que no podés.)")})
                continue
            return texto or "Listo."
        uso_herramientas = True
        resultados = []
        for llamada in mensaje.tool_calls:
            nombre = llamada.function.name
            funcion = HERRAMIENTAS_POR_NOMBRE.get(nombre)
            if funcion is None:
                resultado = f"La herramienta {nombre} no existe."
            else:
                resultado = funcion(**(llamada.function.arguments or {}))
            resultados.append((nombre, str(resultado)))
            mensajes.append({"role": "tool", "content": str(resultado), "tool_name": nombre})
        if all(n in RESPUESTA_DIRECTA and not r.startswith("Error") for n, r in resultados):
            texto = " ".join(al_estilo(r if r.endswith((".", "?", "!")) else r + ".") for _, r in resultados)
            mensajes.append({"role": "assistant", "content": texto})
            return texto
        if _respuesta_directa:
            # Groq ya respondió: se dice tal cual, sin pasar otra vez por Ollama.
            texto, _respuesta_directa = _respuesta_directa, None
            mensajes.append({"role": "assistant", "content": texto})
            return texto
    return "Me trabé intentando hacer eso. Probá pedírmelo de otra forma."


def ia_texto(prompt: str, sistema: str = "", largo: int = 1500, historial: list | None = None) -> str:
    """IA para tareas de texto (redactar, resumir, investigar, responder):
    Groq si hay clave (mejor y más rápido); si no, o si falla, Ollama."""
    mensajes = (([{"role": "system", "content": sistema}] if sistema else []) + list(historial or [])
                + [{"role": "user", "content": prompt}])
    if GROQ_API_KEY:
        import httpx

        cuerpo = {"model": GROQ_MODELO, "messages": mensajes, "temperature": 0.5, "max_completion_tokens": largo}
        if "gpt-oss" in GROQ_MODELO:
            cuerpo["reasoning_effort"] = "low"
        try:
            r = httpx.post("https://api.groq.com/openai/v1/chat/completions",
                           headers={"Authorization": f"Bearer {GROQ_API_KEY}"}, json=cuerpo, timeout=60)
            if r.status_code == 200:
                return (r.json()["choices"][0]["message"].get("content") or "").strip()
            print(f"  [ia] Groq devolvió {r.status_code}; uso el modelo local.")
        except httpx.HTTPError as e:
            print(f"  [ia] Sin conexión con Groq ({e.__class__.__name__}); uso el modelo local.")
    try:
        with gestor.lock:
            r = ollama.chat(model=gestor.modelo(), messages=mensajes, keep_alive=-1,
                            options={**gestor.opciones(), "num_ctx": 16384, "num_predict": largo})
        return re.sub(r"<think>.*?</think>", "", r.message.content or "", flags=re.S).strip()
    except Exception as e:  # noqa: BLE001
        print(f"  [ia] El modelo local tampoco respondió: {e}")
        return ""


class RespuestaIA(str):
    """Texto que escribió la IA: se dice tal cual (sin pasar por al_estilo)."""


# Preguntas que necesitan datos de hoy: se busca en internet antes de responder.
PREGUNTA_ACTUAL = re.compile(
    r"\b(hoy|ayer|anoche|ahora|actual|actualmente|ultim[oa]s?|reciente\w*|noticias?|novedades|precios?|"
    r"cuesta|cuestan|sale|salen|vale|valen|cotiz\w*|dolar|euro|bitcoin|acciones|partido|gano|gana|perdio|"
    r"resultado|salio|estreno|estrena|lanzamiento|lanzo|este ano|esta semana|este mes|202[4-9]|presidente|"
    r"campeon|campeonato|tabla|posiciones|proximo|proxima|juega|murio|todavia|sigue siendo|quien es el|quien es la)\b")
PALABRA_PREGUNTA = re.compile(
    r"^(?:y )?(?:que|quien|quienes|como|cual|cuales|cuando|donde|adonde|por que|porque|para que|cuanto|cuanta|"
    r"cuantos|cuantas|sabes|sabias|conoces|me (?:podes|puedes|podrias) (?:explicar|decir|contar|ayudar)|"
    r"podes explicarme|podrias explicarme|explicame|explica|contame|cuentame|decime (?:si|que|quien|como|cual|"
    r"cuando|donde|por que|cuanto|algo)|es verdad|es cierto|existe|existen|necesito saber|quiero saber|"
    r"ayudame a entender|resolve|resolveme|calcula|calculame|traduci|traduce|dame (?:ideas|un consejo|consejos)|"
    r"recomendame|recomenda|que me recomendas|en que (?:ano|fecha|pais|ciudad))\b")
# Preguntas sobre la PC, la música, etc.: esas las resuelven las herramientas.
PREGUNTA_DE_LA_PC = re.compile(
    r"\b(mi|mis|tengo|tenes abiert\w*|abiert[oa]s|sonando|escuchando|estoy|estas usando|la pc|esta pc|"
    r"computadora|compu|volumen|ventanas?|pestanas?|spotify|discord|canal|microfono|recordatorios?|notas|"
    r"cancion|canciones|tema que|artista|playlist|reproduciendo|"
    r"hora es|que hora|que dia es|fecha es|clima|temperatura hace|llover|llueve|lluvia|portapapeles|copie|"
    r"podes hacer|sabes hacer|te llamas|tu nombre|esta pagina|esta web)\b")


def es_pregunta(pedido: str, t: str) -> bool:
    if PREGUNTA_DE_LA_PC.search(t) or any(t in frases for frases in RESPUESTAS_CORTAS):
        return False
    if len(t.split()) < 3:                 # "¿qué tal?", "¿cómo andás?": charla corta
        return False
    return bool(PALABRA_PREGUNTA.match(t)) or "?" in pedido


def responder_pregunta(pregunta: str, con_web: bool | None = None) -> str | None:
    """Responde una pregunta hablando, con la IA (Groq; si no, Ollama).
    Si la pregunta es sobre algo actual, antes busca en internet."""
    if con_web is None:
        con_web = bool(PREGUNTA_ACTUAL.search(normalizar(pregunta)))
    hoy = datetime.datetime.now()
    sistema = INSTRUCCIONES_GROQ + f"\nHoy es {DIAS[hoy.weekday()]} {hoy.day} de {MESES[hoy.month - 1]} de {hoy.year}."
    prompt = pregunta
    if con_web:
        print("  [pregunta] Busco en internet antes de responder…")
        resultados = hab.buscar_web(pregunta, 5)
        if resultados:
            partes = [f"- {r['titulo']}: {r['resumen']}" for r in resultados]
            try:
                _, texto = hab.descargar_texto(resultados[0]["url"], 3500)
                if texto:
                    partes.append(f"\nTexto de {resultados[0]['url']}:\n{texto}")
            except Exception:  # noqa: BLE001
                pass
            prompt = (f"Pregunta: {pregunta}\n\nResultados de una búsqueda en internet de hoy "
                      f"(usalos para datos actuales; si no alcanzan, decilo y respondé con lo que sepas):\n"
                      + "\n".join(partes))
    respuesta = ia_texto(prompt, sistema=sistema, largo=1500, historial=_historial_para_groq(6))
    respuesta = re.sub(r"\*\*|__|^#+\s*|^[-*]\s+", "", respuesta or "", flags=re.M).strip()
    return RespuestaIA(respuesta) if respuesta else None


# --- Ollama se abre con Jarvis y se cierra con él ---------------------------
OLLAMA_AUTO = os.getenv("JARVIS_OLLAMA_AUTO", "si").strip().lower() not in ("no", "0", "false")
_ollama_cerrado = False


def _ollama_responde() -> bool:
    try:
        ollama.list()
        return True
    except Exception:  # noqa: BLE001
        return False


def _ruta_ollama() -> str | None:
    import shutil

    for ruta in (shutil.which("ollama"),
                 Path(os.getenv("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe",
                 Path(os.getenv("ProgramFiles", r"C:\Program Files")) / "Ollama" / "ollama.exe"):
        if ruta and Path(ruta).is_file():
            return str(ruta)
    return None


def iniciar_ollama() -> None:
    """Si Ollama no está abierto, lo abre en segundo plano (sin ventana) y espera."""
    if not OLLAMA_AUTO or _ollama_responde():
        return
    ruta = _ruta_ollama()
    if not ruta:
        raise RuntimeError("No encontré Ollama instalado. Descargalo de ollama.com e instalalo.")
    print("  [ollama] Abriendo Ollama…")
    sin_ventana = 0x08000000 if os.name == "nt" else 0   # CREATE_NO_WINDOW
    subprocess.Popen([ruta, "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, creationflags=sin_ventana)
    limite = time.time() + 40
    while time.time() < limite:
        if _ollama_responde():
            print("  [ollama] Listo.")
            return
        time.sleep(0.5)
    raise RuntimeError("Abrí Ollama pero no respondió. Probá abrirlo a mano y volvé a iniciar Jarvis.")


def cerrar_ollama() -> None:
    """Cierra Ollama (el servidor, el ícono de la bandeja y el modelo cargado).
    Así se libera la memoria de la placa de video al cerrar Jarvis."""
    global _ollama_cerrado
    if not OLLAMA_AUTO or _ollama_cerrado:
        return
    _ollama_cerrado = True
    procesos = []
    for p in psutil.process_iter(["name"]):
        nombre = (p.info["name"] or "").lower()
        if nombre.startswith("ollama") or nombre in ("llama-server.exe", "ollama_llama_server.exe"):
            procesos.append(p)
    if not procesos:
        return
    print("  [ollama] Cerrando Ollama…")
    for p in procesos:
        try:
            p.terminate()
        except psutil.Error:
            pass
    _, vivos = psutil.wait_procs(procesos, timeout=3)
    for p in vivos:
        try:
            p.kill()
        except psutil.Error:
            pass


def _cerrar_con_la_consola() -> None:
    """Si cerrás la ventana negra (la X de la consola), también se cierra Ollama."""
    import atexit

    atexit.register(cerrar_ollama)
    if os.name != "nt":
        return
    from ctypes import wintypes

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)
    def al_cerrar(evento):
        if evento in (0, 1, 2, 5, 6):    # Ctrl+C, Ctrl+Pausa, cerrar ventana, cerrar sesión, apagar
            cerrar_ollama()
        return False                     # que Windows siga cerrando como siempre
    _cerrar_con_la_consola.manejador = al_cerrar   # que no lo borre el recolector de basura
    ctypes.windll.kernel32.SetConsoleCtrlHandler(al_cerrar, True)


def verificar_ollama() -> None:
    """Chequea que Ollama esté abierto y que los modelos estén descargados."""
    iniciar_ollama()
    try:
        instalados = {m.model for m in ollama.list().models}
    except Exception:  # noqa: BLE001
        raise RuntimeError("No me puedo conectar con Ollama. Abrilo y probá de nuevo.")
    for modelo in {MODELO, MODELO_JUEGO}:
        if modelo not in instalados and f"{modelo}:latest" not in instalados:
            raise RuntimeError(f"Falta el modelo {modelo}. Ejecutá: ollama pull {modelo}")


# ---------------------------------------------------------------------------
# Atajos: pedidos comunes que se resuelven al instante, sin preguntarle al modelo
# ---------------------------------------------------------------------------
ATAJOS = os.getenv("JARVIS_ATAJOS", "si").strip().lower() not in ("no", "0", "false")

SITIOS = {
    "youtube": "youtube.com", "gmail": "mail.google.com", "google": "google.com",
    "netflix": "netflix.com", "twitch": "twitch.tv", "github": "github.com",
    "facebook": "facebook.com", "instagram": "instagram.com", "twitter": "x.com",
    "x": "x.com", "chatgpt": "chatgpt.com", "mercado libre": "mercadolibre.com",
    "google drive": "drive.google.com", "drive": "drive.google.com",
    "google maps": "maps.google.com", "maps": "maps.google.com",
    "reddit": "reddit.com", "amazon": "amazon.com", "tiktok": "tiktok.com",
}
NOMBRES_SITIOS = {"youtube": "YouTube", "github": "GitHub", "chatgpt": "ChatGPT",
                  "tiktok": "TikTok", "x": "X", "google maps": "Google Maps",
                  "google drive": "Google Drive", "mercado libre": "Mercado Libre"}
CARPETAS = r"(descargas|documentos|escritorio|imagenes|fotos|musica|videos)"
ARTICULO = r"(?:el |la |los |las |un |una |mi |mis )?"
TIPO = r"(?:programa |aplicacion |app |juego |pagina |sitio )?"
RESPUESTAS_CORTAS = {
    ("hola", "buenas", "hola jarvis", "buen dia", "buenas tardes", "buenas noches"):
        ["Hola. ¿En qué te ayudo?", "Hola, decime."],
    ("gracias", "muchas gracias", "gracias jarvis", "genial gracias", "perfecto gracias"):
        ["De nada.", "Para eso estoy."],
}


if ESTILO_JARVIS:
    RESPUESTAS_CORTAS = {
        ("hola", "buenas", "hola jarvis", "buen dia", "buenas tardes", "buenas noches"):
            [f"A su servicio, {TRATAMIENTO}.", f"Buenas, {TRATAMIENTO}. ¿En qué puedo asistirlo?"],
        ("gracias", "muchas gracias", "gracias jarvis", "genial gracias", "perfecto gracias"):
            [f"Un placer, {TRATAMIENTO}.", f"Para eso estoy, {TRATAMIENTO}.", "No hay de qué."],
    }


def al_estilo(texto: str) -> str:
    """Pasa las respuestas de los atajos y acciones al tono de JARVIS."""
    if not ESTILO_JARVIS:
        return texto
    T = TRATAMIENTO
    t = texto.strip().rstrip(".")
    reglas = [
        (r"(?:Abrí una pestaña nueva|Cerré la pestaña|Reabrí la última pestaña que cerraste|Pasé a la pestaña siguiente|"
         r"Volví a la pestaña anterior|Volví a la página anterior|Fui a la página siguiente|Recargué la página|Bajé|Subí|"
         r"Fui al principio de la página|Fui al final de la página|Agrandé la página|Achiqué la página|"
         r"Dejé la página en tamaño normal)", lambda m: f"Hecho, {T}."),
        (r"Cerré la (pestaña|ventana) de (.+)", lambda m: f"{m[1].capitalize()} de {m[2]} cerrada, {T}."),
        (r"Minimicé todas las ventanas", lambda m: f"Despejando el escritorio, {T}."),
        (r"Minimicé (.+)", lambda m: f"{m[1]} minimizado, {T}."),
        (r"Maximicé (.+)", lambda m: f"Maximizando {m[1]}, {T}."),
        (r"Restauré (.+)", lambda m: f"{m[1]} restaurado, {T}."),
        (r"Puse (.+) en pantalla completa", lambda m: f"{m[1]} en pantalla completa, {T}."),
        (r"Saqué (.+) de pantalla completa", lambda m: f"Saliendo de pantalla completa, {T}."),
        (r"Puse (.+) a la (izquierda|derecha)", lambda m: f"{m[1]} a la {m[2]}, {T}."),
        (r"Pasé (.+) a la otra pantalla", lambda m: f"{m[1]} en la otra pantalla, {T}."),
        (r"Ahí tiene (.+)", lambda m: f"Aquí tiene {m[1]}, {T}."),
        (r"Cambié a la ventana anterior", lambda m: f"Hecho, {T}."),
        (r"Abrí Google con la búsqueda: (.+)", lambda m: f"Buscando {m[1]} en la red, {T}."),
        (r"Abrí YouTube con la búsqueda: (.+)", lambda m: f"Buscando {m[1]} en YouTube, {T}."),
        (r"Abrí la carpeta (.+)", lambda m: f"Abriendo la carpeta {m[1]}, {T}."),
        (r"Abrí (.+)", lambda m: random.choice([f"Abriendo {m[1]}, {T}.", f"{m[1]} en pantalla, {T}.",
                                                 f"Enseguida, {T}. {m[1]} en marcha."])),
        (r"Subí el volumen.*", lambda m: f"Volumen arriba, {T}."),
        (r"Bajé el volumen.*", lambda m: f"Volumen abajo, {T}."),
        (r"Puse el volumen en (\d+) %", lambda m: f"Volumen al {m[1]} por ciento, {T}."),
        (r"Activé o desactivé el silencio", lambda m: f"Hecho, {T}. Silencio alternado."),
        (r"Son las (.+)", lambda m: f"Son las {m[1]}, {T}."),
        (r"Hoy es (.+)", lambda m: f"Hoy es {m[1]}, {T}."),
        (r"Cerré (.+)", lambda m: f"{re.sub(r'(?i)[.]exe', '', m[1])} cerrado, {T}."),
        (r"El usuario canceló.*", lambda m: f"Cancelado, {T}."),
        (r"Listo, te aviso (.+)", lambda m: f"Entendido, {T}. Le aviso {m[1]}."),
        (r"Lo anoté", lambda m: f"Anotado, {T}."),
        (r"Puse en YouTube: (.+)", lambda m: f"Reproduciendo {m[1]} en YouTube, {T}."),
        (r"Busqué (.+) en (.+)", lambda m: f"Resultados de {m[1]} en {m[2]}, {T}."),
        (r"Creé el archivo (.+?) en Documentos.*", lambda m: f"Archivo {m[1]} creado y abierto, {T}."),
        (r"Listo, lo (?:redacté y lo )?escribí", lambda m: f"Escrito, {T}."),
        (r"Saqué la captura.*", lambda m: f"Captura guardada en Imágenes, {T}."),
        (r"Puse (.+) en Spotify", lambda m: random.choice([f"Reproduciendo {m[1]}, {T}.", f"{m[1]}. Excelente elección, {T}."])),
        (r"Pausé la música", lambda m: f"Música en pausa, {T}."),
        (r"Volví a poner la música", lambda m: f"Reanudando, {T}."),
        (r"Pasé a la siguiente canción", lambda m: f"Siguiente pista, {T}."),
        (r"Volví a la canción anterior", lambda m: f"Pista anterior, {T}."),
        (r"Puse Spotify al (\d+) %", lambda m: f"Spotify al {m[1]} por ciento, {T}."),
        (r"Está sonando (.+)", lambda m: f"Suena {m[1]}, {T}."),
        (r"Alterné tu micrófono en Discord", lambda m: f"Micrófono de Discord alternado, {T}."),
        (r"Silencié tu micrófono en Discord", lambda m: f"Micrófono silenciado, {T}."),
        (r"Activé tu micrófono en Discord", lambda m: f"Micrófono activo, {T}. Lo escuchan."),
        (r"Te ensordecí en Discord", lambda m: f"Audio de Discord cortado, {T}."),
        (r"Volviste a escuchar en Discord", lambda m: f"Audio de Discord restablecido, {T}."),
        (r"Salí del canal de voz de Discord", lambda m: f"Desconectado del canal de voz, {T}."),
        (r"Alterné los auriculares en Discord", lambda m: f"Audio de Discord alternado, {T}."),
        (r"Me uní al canal de voz (.+) del servidor (.+) en Discord",
         lambda m: f"Conectado al canal {m[1]} de {m[2]}, {T}."),
        (r"Me uní al canal de voz (.+) en Discord", lambda m: f"Conectado al canal {m[1]}, {T}."),
        (r"Hay un canal (.+) en (.+)\. ¿En qué servidor\?", lambda m: f"Tiene un canal {m[1]} en {m[2]}, {T}. ¿En cuál?"),
        (r"No encontré (.+)", lambda m: f"Me temo que no encontré {m[1]}, {T}."),
    ]
    for patron, armar in reglas:
        m = re.fullmatch(patron, t)
        if m:
            return armar(m)
    return texto


def _numero(t: str) -> int | None:
    m = re.search(r"\b(\d{1,3})\b", t)
    return int(m.group(1)) if m else None


NUMEROS_PALABRA = {"un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
                   "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "quince": 15, "veinte": 20,
                   "treinta": 30, "cuarenta": 40, "cuarenta y cinco": 45, "media": 0.5, "medio": 0.5}


def _numero_palabra(texto: str) -> float | None:
    texto = texto.strip()
    if re.fullmatch(r"\d+(?:[.,]\d+)?", texto):
        return float(texto.replace(",", "."))
    return NUMEROS_PALABRA.get(texto)


def _resto(pedido: str, palabras_t: int) -> str:
    """El final del pedido ORIGINAL (con tildes y mayúsculas) a partir de la
    palabra número `palabras_t` del texto normalizado."""
    palabras = pedido.strip().split()
    while palabras and normalizar(re.sub(r"[^\w]", "", palabras[0])) in ("jarvis", "che", "dale", ""):
        palabras = palabras[1:]
    return " ".join(palabras[palabras_t:]).strip(" ,.")


def atajo_ventanas(t: str) -> str | None:
    """"Minimizá Spotify", "pantalla completa de YouTube", "ventana de Discord"…"""
    def programa(texto: str | None) -> str | None:
        texto = (texto or "").strip()
        texto = re.sub(r"^(?:el|la|los|las)\s+(?=video|ventana|pestana)", "", texto)
        texto = re.sub(r"^(?:video|el video)$", "youtube", texto)
        if re.search(r"\b(y|despues|luego|tambien)\b", texto):
            return None                      # varios pedidos juntos: mejor el modelo
        return texto

    if re.fullmatch(r"(?:minimiza|minimizame|baja) (?:todo|todas las ventanas)", t):
        return hab.ventana("minimizar_todo")
    if re.fullmatch(r"(?:mostra|mostrame|anda al|ir al|llevame al|volve al)(?: el)? escritorio", t):
        return hab.ventana("mostrar_escritorio")
    if re.fullmatch(r"(?:cambia|pasa|volve) (?:de|a la) ventana(?: anterior)?", t):
        return hab.ventana("cambiar")

    # Salir de pantalla completa (va antes de "pantalla completa")
    m = re.fullmatch(r"(?:sali|salir|saca|sacale|quita|quitale|desactiva)(?: de)? (?:la )?pantalla completa"
                     r"(?: (?:de|del|en|a|al) (.+))?", t)
    if m and programa(m.group(1)) is not None:
        return hab.ventana("salir_pantalla_completa", programa(m.group(1)))
    m = (re.fullmatch(r"(?:pone|poneme|pone en|hace|haceme|activa|activame)? ?(?:la |en )?pantalla completa "
                      r"(?:de|del|en|a|al|con) (.+)", t)
         or re.fullmatch(r"(?:pone|poneme|pasa|deja) (.+?) en pantalla completa", t))
    if m and programa(m.group(1)) is not None:
        return hab.ventana("pantalla_completa", programa(m.group(1)))

    acciones = (("minimizar", r"minimiza|minimizame|minimizar"),
                ("maximizar", r"maximiza|maximizame|maximizar"),
                ("restaurar", r"restaura|restaurame"))
    for accion, verbos in acciones:
        m = re.fullmatch(rf"(?:{verbos})(?:la|lo)?(?: (.+))?", t)
        if m and programa(m.group(1)) is not None:
            return hab.ventana(accion, programa(m.group(1)))

    m = re.fullmatch(r"(?:cerra|cerrame) (?:la |esta )?(ventana|pestana)(?: (?:de|del) (.+))?", t)
    if m and (m.group(1) == "ventana" or m.group(2)) and programa(m.group(2)) is not None:
        return hab.ventana("cerrar", programa(m.group(2)))

    m = re.fullmatch(r"(?:pone|poneme|move|movi|manda|mandame|tira|pasa|pasame|lleva) (.+?) "
                     r"(?:a la|al lado|del lado|hacia la) (izquierda|derecha)", t)
    if m and programa(m.group(1)) is not None:
        return hab.ventana(m.group(2), programa(m.group(1)))
    m = re.fullmatch(r"(?:pone|move|movi|manda|mandame|tira|pasa|pasame|lleva) (.+?) "
                     r"(?:a|al|en) (?:la )?(?:otra pantalla|otro monitor|segunda pantalla|segundo monitor)", t)
    if m and programa(m.group(1)) is not None:
        return hab.ventana("otra_pantalla", programa(m.group(1)))

    # Traer una ventana adelante
    m = re.fullmatch(r"(?:(?:mostra|mostrame|trae|traeme|abri|abrime|anda a|ir a|cambia a|pasa a|pasame a|"
                     r"volve a|llevame a|enfoca|pone)(?: la)? )?ventana (?:de|del) (.+)", t)
    if m and programa(m.group(1)) is not None:
        return hab.ventana("mostrar", programa(m.group(1)))
    m = re.fullmatch(r"(?:mostrame|traeme|trae|anda a|cambia a|pasa a|pasame a|volve a|llevame a) (.+)", t)
    if m and programa(m.group(1)) and hab.es_ventana_conocida(programa(m.group(1))):
        respuesta = hab.ventana("mostrar", programa(m.group(1)))
        if not respuesta.startswith("No encontr"):
            return respuesta              # si no está abierta, sigue el camino normal (abrirla, etc.)
    return None


def atajo_habilidades(pedido: str, t: str) -> str | None:
    """Atajos para las habilidades nuevas (antes del resto, porque capturan
    texto libre que puede tener "y" adentro)."""
    def contenido(m) -> str:
        return _resto(pedido, len(t[:m.start(m.lastindex)].split()))

    respuesta = atajo_ventanas(t)
    if respuesta is not None:
        return respuesta

    # Recordatorios y temporizadores
    m = re.match(r"(?:recordame|recordarme|avisame|acordame|recorda)(?: que)? (?:en|dentro de) "
                 r"(\d+(?:[.,]\d+)?|un|una|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|quince|veinte|"
                 r"treinta|cuarenta|media|medio) (segundos?|minutos?|horas?)(?: (?:que|de|para|a))? ?(.*)", t)
    if m:
        n = _numero_palabra(m.group(1)) or 1
        minutos = n / 60 if m.group(2).startswith("seg") else n * 60 if m.group(2).startswith("hora") else n
        mensaje = _resto(pedido, len(t[:m.start(3)].split())) if m.group(3) else "se terminó el tiempo"
        return hab.recordatorio(minutos=minutos, mensaje=mensaje)
    m = re.match(r"(?:pone|poneme|arranca|activa)? ?(?:un )?(?:temporizador|timer|cronometro|alarma) "
                 r"(?:de|por|en) (\d+(?:[.,]\d+)?|un|una|dos|tres|cuatro|cinco|diez|quince|veinte|treinta|media) "
                 r"(segundos?|minutos?|horas?)", t)
    if m:
        n = _numero_palabra(m.group(1)) or 1
        minutos = n / 60 if m.group(2).startswith("seg") else n * 60 if m.group(2).startswith("hora") else n
        return hab.recordatorio(minutos=minutos, mensaje="se terminó el tiempo del temporizador")
    m = re.match(r"(?:recordame|avisame|acordame|recorda)(?: que)? a las (\d{1,2})(?:(?::| y | )(\d{2}))?"
                 r"(?: (?:de la manana|de la tarde|de la noche|hs|horas))?(?: (?:que|de|para|a))? ?(.*)", t)
    if m:
        hora, minuto = int(m.group(1)), int(m.group(2) or 0)
        if re.search(r"de la (tarde|noche)", t) and hora < 12:
            hora += 12
        mensaje = _resto(pedido, len(t[:m.start(3)].split())) if m.group(3) else "es la hora"
        return hab.recordatorio_a_las(hora=hora, minuto=minuto, mensaje=mensaje)
    if re.fullmatch(r"(?:cancela|borra|elimina|saca)(?: todos)? (?:los |mis )?(?:recordatorios|temporizadores|alarmas)", t):
        return hab.cancelar_recordatorios()

    # Escribir donde está el cursor
    m = re.match(r"(?:escribi|escribime|escribe|tipea|tipeame|dicta)(?: esto| lo siguiente)? (.+)", t)
    if m:
        resto = contenido(m)
        redactar = bool(re.match(r"(?:un|una|el|la) (?:mail|email|correo|mensaje|texto|respuesta|carta|parrafo|"
                                 r"tweet|post|comentario|resumen|nota|descripcion|presentacion|invitacion)\b",
                                 m.group(1)))
        return hab.escribir(texto=resto, redactar=redactar)

    # Anotar y leer notas
    m = re.match(r"(?:anota|anotame|apunta|apuntame|toma nota|guarda una nota)(?: que| de)? (.+)", t)
    if m:
        return hab.anotar(texto=contenido(m))
    if re.fullmatch(r"(?:lee|leeme|decime|cuales son)(?: mis| las)? (?:ultimas )?notas", t):
        return hab.leer_notas(cantidad=5)

    # Investigar
    m = re.match(r"(?:investiga|investigame|averigua|averiguame|hace una investigacion|haceme una investigacion|"
                 r"busca informacion|buscame informacion)(?: sobre| acerca de| de| que)? (.+)", t)
    if m:
        return hab.investigar(tema=contenido(m))

    # Crear archivos
    m = re.match(r"(?:crea|creame|haceme|hace|arma|armame|genera|generame) (?:un|una) "
                 r"(archivo|documento|word|txt|texto|lista|tabla|excel|csv|planilla|pagina web|html|markdown)\b ?(.*)", t)
    if m:
        tipo = m.group(1)
        formato = ("word" if tipo in ("word", "documento") else "csv" if tipo in ("tabla", "excel", "csv", "planilla")
                   else "html" if tipo in ("pagina web", "html") else "markdown" if tipo == "markdown" else "txt")
        return hab.crear_archivo(descripcion=_resto(pedido, 1), formato=formato)
    return None


def atajo(pedido: str) -> str | None:
    """Si el pedido es uno de los comunes, lo hace y devuelve la respuesta.
    Si no, devuelve None y el pedido va al modelo."""
    # Saca signos de puntuación, pero no los puntos de "github.com".
    t = normalizar(re.sub(r"[¿?¡!,;:]|\.(?=\s|$)", " ", pedido))
    t = re.sub(r"^(?:jarvis|che|dale)\s+", "", t)
    t = re.sub(r"\s*\b(?:por favor|porfa|porfis)\b\s*", " ", t).strip()
    if not t:
        return None
    respuesta = atajo_habilidades(pedido, t)
    if respuesta is not None:
        return respuesta
    if es_pregunta(pedido, t):
        respuesta = responder_pregunta(pedido.strip())
        if respuesta:
            return respuesta
    # Varios pedidos juntos ("abrí Spotify y subí el volumen"): mejor el modelo.
    if re.search(r"\b(y|despues|luego|tambien)\b", t) and len(t.split()) > 3:
        return None

    for frases, respuestas in RESPUESTAS_CORTAS.items():
        if t in frases:
            return random.choice(respuestas)

    ahora = datetime.datetime.now()
    if re.fullmatch(r"(que hora es|que hora tenes|decime la hora|la hora|hora)", t):
        return f"Son las {ahora:%H:%M}."
    if re.fullmatch(r"(que dia es hoy|que dia es|que fecha es hoy|que fecha es|la fecha)", t):
        return f"Hoy es {DIAS[ahora.weekday()]} {ahora.day} de {MESES[ahora.month - 1]}."

    # Discord: respuesta a "¿en qué servidor?"
    if _discord_pendiente and time.time() - _discord_pendiente["hora"] < 60:
        import difflib

        servidores = _discord_pendiente["servidores"]
        respuesta = re.sub(r"^(?:en |el |del |al |de )+(?:servidor |server )?(?:de )?", "", t).strip()
        orden = {"primero": 0, "el primero": 0, "segundo": 1, "el segundo": 1, "tercero": 2, "el tercero": 2}
        elegido = None
        if respuesta in orden and orden[respuesta] < len(servidores):
            elegido = servidores[orden[respuesta]]
        else:
            norm = [normalizar(x) for x in servidores]
            coincide = [x for x, n in zip(servidores, norm) if respuesta and (respuesta in n or n in respuesta)]
            parecido = difflib.get_close_matches(respuesta, norm, n=1, cutoff=0.6)
            elegido = coincide[0] if coincide else (servidores[norm.index(parecido[0])] if parecido else None)
        if elegido:
            return discord_unirse_canal(canal=_discord_pendiente["canal"], servidor=elegido)

    # Discord
    if re.search(r"\b(microfono|mic)\b", t):
        if re.search(r"\b(desmutea|desmuteame|activa|activame|prende|prendeme|habilita|abri)\b", t):
            return discord_microfono(accion="activar")
        if re.search(r"\b(silencia|silenciame|mutea|muteame|desactiva|apaga|apagame|corta|cerra)\b", t):
            return discord_microfono(accion="silenciar")
    if re.search(r"\b(desensordece|desensordeceme|undeafen)\b", t) or re.search(r"\bdeja de ensordecer", t):
        return discord_microfono(accion="dejar_de_ensordecer")
    if re.search(r"\b(ensordece|ensordeceme|deafen)\b", t):
        return discord_microfono(accion="ensordecer")
    if re.fullmatch(r"(?:sali|salite|sacame|desconectame|desconectate|colga|corta)"
                    r"(?: del?| de la)?(?: canal(?: de voz)?| llamada| voz| discord)?(?: de discord)?", t) \
            and re.search(r"\b(canal|llamada|voz|discord|colga)\b", t):
        return discord_salir_canal()
    m = re.fullmatch(r"(?:unime|unite|uni|unirme|conectame|conectate|entra|meteme|pasame|metete)"
                     r" (?:a|al|en|en el)(?: canal(?: de voz)?)?(?: de)? (.+?)"
                     r"(?: (?:del servidor|en el servidor) (.+?))?(?: (?:en|de) discord)?", t)
    if m and ("canal" in t or "discord" in t):
        nombre = m.group(1).strip()
        return discord_unirse_canal(canal="" if nombre == "discord" else nombre, servidor=(m.group(2) or "").strip())

    # Navegador
    acciones_nav = [
        (r"(?:abri )?(?:una )?(?:nueva pestana|pestana nueva)|abri una pestana", "nueva_pestana"),
        (r"cerra (?:la |esta )?pestana", "cerrar_pestana"),
        (r"(?:reabri|volve a abrir) (?:la )?(?:ultima )?pestana", "reabrir_pestana"),
        (r"(?:siguiente|proxima|otra) pestana|pasa de pestana", "siguiente_pestana"),
        (r"pestana anterior", "anterior_pestana"),
        (r"(?:volve|anda|ir) (?:para )?atras|pagina anterior|atras", "atras"),
        (r"(?:anda|ir) (?:para )?adelante|pagina siguiente", "adelante"),
        (r"(?:recarga|actualiza|refresca)(?: la pagina)?", "recargar"),
        (r"(?:baja|bajame|scrollea)(?: la pagina| un poco| para abajo)+|scrollea", "bajar"),
        (r"(?:subi|subime|scrollea)(?: la pagina| un poco| para arriba)+", "subir"),
        (r"(?:anda|ir|volve) (?:al principio|arriba de todo)(?: de la pagina)?", "arriba_de_todo"),
        (r"(?:anda|ir) (?:al final|abajo de todo)(?: de la pagina)?", "abajo_de_todo"),
        (r"(?:agranda|acerca)(?: la pagina)?|mas zoom", "acercar"),
        (r"(?:achica|aleja)(?: la pagina)?|menos zoom", "alejar"),
        (r"(?:pone |activa |saca )?(?:la )?pantalla completa", "pantalla_completa"),
        (r"(?:guarda|agrega)(?: (?:esta|la) pagina)? (?:en|a) (?:favoritos|marcadores)", "guardar_favorito"),
    ]
    for patron, accion in acciones_nav:
        if re.fullmatch(patron, t):
            return hab.navegador(accion=accion)

    # YouTube: poner un video directo
    m = re.fullmatch(r"(?:pone|poneme|reproduci|reproducime|pasa|pasame|mostrame)(?: el video de| el video| un video de)? "
                     r"(?:en youtube (.+)|(.+?) en youtube)", t) or \
        re.fullmatch(r"(?:pone|poneme|reproduci|mostrame) el video de (.+)", t)
    if m:
        consulta = next(g for g in m.groups() if g)
        return hab.youtube_reproducir(busqueda=consulta)

    # Buscar dentro de un sitio
    sitios = (r"youtube|google|imagenes|google imagenes|noticias|google maps|maps|el mapa|wikipedia|mercado libre|"
              r"mercadolibre|amazon|github|reddit|steam|twitch|spotify|netflix|twitter|x|el traductor|traductor")
    m = re.fullmatch(rf"(?:busca|buscame|buscar) (.+?) en ({sitios})", t) or \
        re.fullmatch(rf"(?:busca|buscame|buscar) en ({sitios}) (.+)", t)
    if m:
        a, b = m.groups()
        sitio, consulta = (b, a) if re.fullmatch(sitios, b) else (a, b)
        sitio = re.sub(r"^el ", "", sitio)
        return hab.buscar_en_sitio(sitio=sitio, busqueda=consulta)

    # Leer / resumir la página que estás viendo
    if re.fullmatch(r"(?:resumi|resumime|lee|leeme|explicame|traduci|traduceme)(?: (?:esta|la|esa))? (?:pagina|nota|articulo)"
                    r"(?: (?:que estoy viendo|abierta|actual))?(?: al \w+)?", t) \
            or re.match(r"que dice (?:esta|la|esa) (?:pagina|nota|articulo)", t):
        return hab.leer_pagina(pedido=pedido)

    # Clima
    m = (re.fullmatch(r"(?:como esta|que tal|como va a estar|decime|como viene)? ?el (?:clima|tiempo)"
                      r"(?: (hoy|manana|ahora))?(?: en (.+?))?(?: (hoy|manana))?", t)
         or re.fullmatch(r"(?:que tiempo|cuantos grados|que temperatura) (?:hace|va a hacer)(?: (hoy|manana|ahora))?"
                         r"(?: en (.+?))?(?: (hoy|manana))?", t)
         or re.fullmatch(r"(?:va a llover|llueve)(?: (hoy|manana))?(?: en (.+?))?(?: (hoy|manana))?", t))
    if m:
        dia = "manana" if "manana" in t else "hoy" if ("hoy" in t or "llover" in t) else "ahora"
        ciudad = m.group(2) or ""
        return hab.clima(ciudad=ciudad, dia=dia)

    # Captura de pantalla
    if re.fullmatch(r"(?:saca|sacame|hace|haceme|toma)(?: una)? (?:captura|screenshot|foto)(?: de (?:la )?pantalla)?", t):
        return hab.captura_pantalla()

    # Portapapeles
    m = re.fullmatch(r"(lee|leeme|resumi|resumime|traduci|traduceme|explicame|explica|corregi|corregime)"
                     r" (?:lo que (?:copie|tengo copiado)|el texto copiado|el portapapeles|lo copiado)(?: al (\w+))?", t)
    if m:
        verbo = m.group(1)
        accion = ("leer" if verbo.startswith("le") else "resumir" if verbo.startswith("resum")
                  else "traducir" if verbo.startswith("traduc") else "corregir" if verbo.startswith("corre") else "explicar")
        return hab.portapapeles(accion=accion, detalle=m.group(2) or "")

    # Spotify (solo si está configurado)
    if SPOTIFY_CLIENT_ID:
        if re.fullmatch(r"(pausa|pausala|para|frena|detene|deten|stop)( la musica| la cancion| el tema| spotify)?", t):
            return spotify_control(accion="pausar", valor=0)
        if re.fullmatch(r"(segui|segui con|reanuda|continua|volve a poner|play|pone play|dale play)( la musica| spotify| la cancion)?", t):
            return spotify_control(accion="seguir", valor=0)
        if re.fullmatch(r"(siguiente|la siguiente|proxima|pasa|pasala|salta|saltea|cambia)"
                        r"( cancion| tema| de tema| de cancion| esta| la cancion| el tema)?", t):
            return spotify_control(accion="siguiente", valor=0)
        if re.fullmatch(r"(anterior|la anterior|volve a la anterior|tema anterior|cancion anterior|volve)( cancion| tema)?", t):
            return spotify_control(accion="anterior", valor=0)
        if re.fullmatch(r"(que (cancion|tema) (es esta|es este|es|esta sonando|suena)|que esta sonando|que suena)", t):
            return spotify_control(accion="que_suena", valor=0)
        m = re.fullmatch(r"(?:pone|bajale|subile|deja)? ?(?:el )?volumen de spotify (?:al|a|en) (\d{1,3})", t)
        if m:
            return spotify_control(accion="volumen", valor=int(m.group(1)))
        if re.fullmatch(r"(?:pone|activa) (?:el )?(?:modo )?aleatorio", t):
            return spotify_control(accion="aleatorio", valor=1)
        m = re.fullmatch(r"(?:pone|poneme|reproduci|reproducime|reproduce|pasa|pasame|tira|tirame|toca|tocame|"
                         r"quiero escuchar|escuchemos|ponete|mete|metele)"
                         r" (?:(?:la )?cancion |(?:el )?tema |(?:el )?album |(?:el )?disco |(?:la |mi )?playlist |(?:mi )?lista |"
                         r"musica de |algo de |canciones de |temas de )?(.+?)(?: en spotify)?", t)
        if m and not t.startswith(("pone el volumen", "pone volumen")):
            pedido_m = m.group(0)
            objetivo = m.group(1).strip()
            if re.search(r"\b(album|disco)\b", pedido_m):
                tipo = "album"
            elif re.search(r"\b(playlist|lista)\b", pedido_m):
                tipo = "playlist"
            elif re.search(r"\b(musica de|algo de|canciones de|temas de)\b", pedido_m):
                tipo = "artista"
            else:
                tipo = "cancion"
            if objetivo in ("musica", "algo", "la musica", "spotify"):
                return spotify_control(accion="seguir", valor=0)
            if objetivo.startswith(("musica ", "algo para ", "algo tranqui")):
                tipo = "playlist"  # "poné música para estudiar" -> una playlist
            resultado = spotify_reproducir(busqueda=objetivo, tipo=tipo)
            return resultado.removeprefix("Error: ")

    # Volumen
    if re.search(r"\b(silencia|silenciar|silencialo|mutea|mutealo|mute)\b", t) or \
            re.search(r"\b(saca|quita|quitale|sacale) el sonido\b", t):
        return volumen(accion="silenciar", porcentaje=0)
    m = re.search(r"volumen (?:al|a|en) (\d{1,3})", t)
    if m:
        return volumen(accion="fijar", porcentaje=int(m.group(1)))
    if re.search(r"\b(subi|sube|subile|subime|subilo|aumenta|subir)\b", t) and \
            ("volumen" in t or re.fullmatch(r"(subilo|subile|subi|subime)( \d+)?", t)):
        return volumen(accion="subir", porcentaje=_numero(t) or 10)
    if re.search(r"\b(baja|bajale|bajame|bajalo|disminui|bajar)\b", t) and \
            ("volumen" in t or re.fullmatch(r"(bajalo|bajale|baja|bajame)( \d+)?", t)):
        return volumen(accion="bajar", porcentaje=_numero(t) or 10)

    # Buscar
    m = re.fullmatch(r"(?:busca|buscame|buscar|busques) en youtube (.+)", t)
    if m:
        return abrir_web(url="youtube.com/results?search_query=" + quote_plus(m.group(1))) \
            .replace("youtube.com", f"YouTube con la búsqueda: {m.group(1)}")
    m = re.fullmatch(r"(?:busca|buscame|buscar|fijate|averigua)(?: en internet)? (.+)", t)
    if m and PALABRA_PREGUNTA.match(m.group(1)) and not PREGUNTA_DE_LA_PC.search(m.group(1)):
        respuesta = responder_pregunta(m.group(1), con_web=True)
        if respuesta:
            return respuesta
    m = re.fullmatch(r"(?:busca|buscame|buscar|googlea|googleame)(?: en google)? (.+)", t)
    if m:
        return buscar_google(consulta=m.group(1))

    # Abrir carpetas, sitios y aplicaciones
    verbo_abrir = r"(?:abri|abre|abrime|abrir|ejecuta|ejecutame|inicia|iniciame|lanza|arranca|entra a|anda a)"
    m = re.fullmatch(verbo_abrir + r" (?:la |mi |mis )?(?:carpeta (?:de )?(?:mis |las |los )?)?" + CARPETAS, t)
    if m:
        return abrir_carpeta(carpeta=m.group(1))
    m = re.fullmatch(verbo_abrir + " " + ARTICULO + TIPO + r"(.+)", t)
    if m:
        objetivo = m.group(1).strip()
        if objetivo in SITIOS:
            abrir_web(url=SITIOS[objetivo])
            return f"Abrí {NOMBRES_SITIOS.get(objetivo, objetivo.capitalize())}."
        direccion = objetivo.replace(" punto ", ".").replace(" ", "")
        if re.fullmatch(r"[\w-]+(\.[\w-]+)+(/\S*)?", direccion):
            return abrir_web(url=direccion)
        resultado = abrir_app(nombre=objetivo)
        return None if resultado.startswith(("No encontré", "Error")) else resultado

    # Cerrar aplicaciones (pide confirmación)
    m = re.fullmatch(r"(?:cerra|cierra|cerrame|cerrar|mata|matame) " + ARTICULO + TIPO + r"(.+)", t)
    if m:
        return cerrar_app(nombre=m.group(1).strip())
    return None


# ---------------------------------------------------------------------------
# Bucle principal
# ---------------------------------------------------------------------------
if ESTILO_JARVIS:
    FRASES = {
        "saludos": [f"A su servicio, {TRATAMIENTO}.", f"Sistemas en línea, {TRATAMIENTO}. ¿En qué puedo ayudarlo?",
                    f"Lo escucho, {TRATAMIENTO}.", f"Para usted, siempre, {TRATAMIENTO}."],
        "inicio": "Todos los sistemas en línea.",
        "despedida": f"Como usted diga, {TRATAMIENTO}. Quedo en espera.",
        "ya_despierto": f"Ya estoy despierto, {TRATAMIENTO}. Lo escucho.",
    }
else:
    FRASES = {
        "saludos": ["Sistemas en línea. ¿Qué necesitás?", "A tus órdenes.", "Acá estoy. ¿En qué te ayudo?"],
        "inicio": "Jarvis en línea.",
        "despedida": "Hasta luego.",
        "ya_despierto": "Ya estoy despierto. Decime.",
    }


def preparar() -> None:
    """Carga todo lo que hace falta antes de empezar."""
    if os.name != "nt":
        print("Aviso: Jarvis está pensado para Windows; varias acciones no van a andar acá.")
    verificar_ollama()
    gestor.actualizar()  # carga el modelo en la placa o en la RAM según si jugás
    if DISPOSITIVO == "auto":
        threading.Thread(target=gestor.vigilar, daemon=True).start()
    if not MODO_TEXTO:
        cargar_whisper()
    if os.name == "nt":
        print("Cargando la lista de aplicaciones...")
        obtener_apps_instaladas()
    documentos = ruta_carpeta_windows(CARPETAS_CONOCIDAS["documentos"][0]) or Path.home() / "Documents"
    imagenes = ruta_carpeta_windows(CARPETAS_CONOCIDAS["imagenes"][0]) or Path.home() / "Pictures"
    hab.iniciar(ia=ia_texto, decir=hablar, avisar=cola_avisos.put, documentos=documentos, imagenes=imagenes,
                al_frente=_proceso_al_frente if os.name == "nt" else (lambda: ""),
                traer=traer_al_frente, ciudad=CIUDAD)


def atender(mensajes: list, pedido: str) -> None:
    """Resuelve el pedido (con un atajo o con el modelo) y dice la respuesta."""
    if ui:
        ui.set_estado("pensando")
    global _mensajes_actuales
    _mensajes_actuales = mensajes          # para que las preguntas tengan el contexto de la charla
    inicio = time.time()
    respuesta = atajo(pedido) if ATAJOS else None
    if respuesta and not isinstance(respuesta, RespuestaIA):
        respuesta = al_estilo(respuesta.removeprefix("Error: "))
    if respuesta:
        print(f"  [tiempos] atajo: {time.time() - inicio:.1f} s")
        # Queda en el historial para que el modelo sepa qué pasó.
        mensajes += [{"role": "user", "content": pedido}, {"role": "assistant", "content": respuesta}]
    else:
        respuesta = responder(mensajes, pedido)
    hablar(respuesta)
    mensajes[:] = recortar_historial(mensajes)


def bucle_texto() -> None:
    """Modo texto en la consola (python jarvis.py --texto)."""
    try:
        preparar()
    except RuntimeError as e:
        print(e)
        sys.exit(1)
    mensajes: list = [{"role": "system", "content": INSTRUCCIONES}]
    print(f"Jarvis listo (modo texto). Dispositivo: {DISPOSITIVO}. Ctrl+C para salir.")
    while True:
        try:
            pedido = escuchar()
            if pedido:
                atender(mensajes, pedido)
        except KeyboardInterrupt:
            print("\nChau.")
            break
        except Exception as e:  # noqa: BLE001
            print(f"  [error] {e}")


def al_estilo_aviso(texto: str) -> str:
    if ESTILO_JARVIS and texto.startswith("Recordatorio: "):
        return f"{TRATAMIENTO.capitalize()}, le recuerdo: {texto[len('Recordatorio: '):]}"
    return texto


def bucle_voz() -> None:
    """Modo normal: escucha siempre y se despierta con "Jarvis, wake up"."""
    global oido
    try:  # la voz de Windows usa COM, que hay que iniciar en cada hilo
        import comtypes

        comtypes.CoInitialize()
    except Exception:  # noqa: BLE001
        pass

    try:
        ui.set_aviso("INICIANDO SISTEMAS")
        preparar()
        oido = Oido()
        oido.iniciar()
        ui.fuente_nivel = lambda: oido.nivel
        ui.fuente_nivel_voz = nivel_voz
    except Exception as e:  # noqa: BLE001
        print(f"  [error] {e}")
        ui.set_estado("error")
        ui.mensaje("jarvis", str(e))
        return

    mensajes: list = [{"role": "system", "content": INSTRUCCIONES}]
    despierto = False
    ultimo = time.time()

    def dormir():
        nonlocal despierto
        despierto = False
        ui.set_estado("dormido")
        ui.set_aviso("EN ESPERA · DECÍ «JARVIS, WAKE UP»")
        print("  [dormido] Decí 'Jarvis, wake up' para despertarme.")

    print(f"Jarvis listo. Decí 'Jarvis, wake up' o mantené {TECLA.upper()}. Para salir: clic derecho en la orbe > Cerrar Jarvis.")
    hablar(FRASES["inicio"])
    dormir()

    while True:
        try:
            evento = oido.siguiente(1.0)
            if evento is None:
                try:
                    aviso = cola_avisos.get_nowait()
                    hablar(al_estilo_aviso(aviso))
                    ui.set_estado("escuchando" if despierto else "dormido")
                except queue.Empty:
                    pass
                if despierto and time.time() - ultimo > ESPERA:
                    dormir()
                continue

            tipo, dato = evento
            if tipo == "voz" and not despierto:
                # Dormido: solo nos interesa la frase de activación.
                if len(dato) > FS * 4:  # frases largas no son "Jarvis, wake up"
                    continue
                oido.pausado = True
                frase = transcribir_activacion(dato)
                oido.vaciar()
                oido.pausado = False
                if frase:
                    print(f"  (escuché: {frase})")
                if es_activacion(frase):
                    despierto = True
                    hablar(random.choice(FRASES["saludos"]))
                    ui.set_estado("escuchando")
                    ultimo = time.time()
                continue

            # Despierto, o usaste la tecla / la caja de texto: es un pedido.
            if tipo != "texto":
                ui.set_estado("pensando")
            pedido = dato if tipo == "texto" else transcribir(dato)
            if not pedido:
                ui.set_estado("escuchando" if despierto else "dormido")
                continue
            print(f"Vos: {pedido}")
            ui.mensaje("vos", pedido)

            if es_despedida(pedido):
                hablar(FRASES["despedida"])
                dormir()
                continue
            if es_activacion(pedido):
                hablar(FRASES["ya_despierto"])
            else:
                atender(mensajes, pedido)
            despierto = True
            ultimo = time.time()
            ui.set_estado("escuchando")
        except Exception as e:  # noqa: BLE001
            print(f"  [error] {e}")
            ui.set_estado("error")
            ui.mensaje("jarvis", "Hubo un error. Mirá la consola para ver el detalle.")
            time.sleep(2)
            ui.set_estado("escuchando" if despierto else "dormido")


def main() -> None:
    global ui
    _cerrar_con_la_consola()
    if MODO_TEXTO:
        bucle_texto()
        return

    from interfaz import Interfaz

    ui = Interfaz()
    threading.Thread(target=bucle_voz, daemon=True).start()
    ui.run()       # la ventana ocupa el hilo principal hasta que la cerrás
    cerrar_ollama()
    os._exit(0)    # al cerrar la ventana se cierra todo


if __name__ == "__main__":
    # Si se abre con pyw (sin consola), los mensajes van a jarvis.log.
    if sys.stdout is None:
        sys.stdout = sys.stderr = open(Path(__file__).with_name("jarvis.log"), "a",
                                       encoding="utf-8", buffering=1)
    main()
