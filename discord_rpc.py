"""
Control de tu Discord (el de esta PC) por RPC local.

Discord abre una "tubería" local (discord-ipc-0) para que otros programas lo
controlen. Para usarla hace falta una app propia en el portal de desarrolladores
de Discord y autorizarla una vez (ver conectar_discord.py).

Con eso Jarvis puede: entrar y salir de canales de voz, silenciar y activar el
micrófono, y ensordecer, sin tocar la ventana de Discord.
"""

import json
import os
import re
import struct
import time
import unicodedata
import uuid
from pathlib import Path

TOKEN = Path(__file__).with_name(".discord_token")
HISTORIAL = Path(__file__).with_name(".discord_historial.json")  # canales que más usás
PERMISOS = ["rpc", "rpc.voice.read", "rpc.voice.write"]
API = "https://discord.com/api/v10"

HANDSHAKE, FRAME, CLOSE, PING, PONG = 0, 1, 2, 3, 4
TIPOS_VOZ = (2, 13)  # canal de voz y escenario


class ErrorDiscord(Exception):
    pass


class CanalAmbiguo(ErrorDiscord):
    """Hay canales con ese nombre en varios servidores y no se sabe cuál."""

    def __init__(self, nombre: str, opciones: list[dict]):
        self.nombre, self.opciones = nombre, opciones
        super().__init__(f"hay varios canales {nombre}")


NUMEROS = {"cero": "0", "uno": "1", "una": "1", "dos": "2", "tres": "3", "cuatro": "4", "cinco": "5",
           "seis": "6", "siete": "7", "ocho": "8", "nueve": "9", "diez": "10", "primero": "1",
           "segundo": "2", "tercero": "3", "one": "1", "two": "2", "three": "3"}
RELLENO = {"canal", "de", "voz", "el", "la", "los", "las", "del", "sala"}


def _normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"[^\w\s]|_", " ", texto.lower())   # saca emojis y símbolos
    texto = re.sub(r"(\d+)", r" \1 ", texto)               # "sala1" -> "sala 1"
    palabras = [NUMEROS.get(p, p) for p in texto.split()]  # "sala uno" -> "sala 1"
    return " ".join(palabras)


class DiscordRPC:
    def __init__(self, client_id: str, client_secret: str, redirect: str = "http://localhost") -> None:
        if not client_id or not client_secret:
            raise ErrorDiscord("faltan DISCORD_CLIENT_ID y DISCORD_CLIENT_SECRET en .env")
        self.client_id, self.client_secret, self.redirect = client_id, client_secret, redirect
        self._tubo = None
        self._canales: list[dict] = []
        self._canales_hora = 0.0

    # --- conexión de bajo nivel -----------------------------------------------
    def _abrir_tubo(self):
        if os.name == "nt":
            base = r"\\?\pipe\discord-ipc-{}"
        else:  # Linux/macOS (por si acaso)
            carpeta = os.environ.get("XDG_RUNTIME_DIR") or os.environ.get("TMPDIR") or "/tmp"
            base = os.path.join(carpeta, "discord-ipc-{}")
        for i in range(10):
            ruta = base.format(i)
            try:
                if os.name == "nt":
                    return open(ruta, "r+b", buffering=0)
                import socket

                s = socket.socket(socket.AF_UNIX)
                s.connect(ruta)
                return s.makefile("rwb", buffering=0)
            except OSError:
                continue
        raise ErrorDiscord("Discord no está abierto (no encontré su conexión local)")

    def _enviar(self, codigo: int, datos: dict) -> None:
        cuerpo = json.dumps(datos).encode("utf-8")
        self._tubo.write(struct.pack("<II", codigo, len(cuerpo)) + cuerpo)

    def _leer_exacto(self, n: int) -> bytes:
        datos = b""
        while len(datos) < n:
            parte = self._tubo.read(n - len(datos))
            if not parte:
                raise ErrorDiscord("Discord cerró la conexión")
            datos += parte
        return datos

    def _recibir(self) -> tuple[int, dict]:
        codigo, largo = struct.unpack("<II", self._leer_exacto(8))
        return codigo, json.loads(self._leer_exacto(largo).decode("utf-8"))

    def conectar(self) -> None:
        if self._tubo:
            return
        self._tubo = self._abrir_tubo()
        self._enviar(HANDSHAKE, {"v": 1, "client_id": self.client_id})
        codigo, datos = self._recibir()
        if codigo == CLOSE or datos.get("evt") == "ERROR":
            self.cerrar()
            raise ErrorDiscord(f"Discord rechazó la conexión: {datos.get('message') or datos}")

    def cerrar(self) -> None:
        try:
            if self._tubo:
                self._tubo.close()
        except OSError:
            pass
        self._tubo = None

    def comando(self, cmd: str, args: dict | None = None) -> dict:
        """Manda un comando y espera SU respuesta (ignora otros mensajes)."""
        nonce = str(uuid.uuid4())
        self._enviar(FRAME, {"cmd": cmd, "args": args or {}, "nonce": nonce})
        while True:
            codigo, datos = self._recibir()
            if codigo == PING:
                self._enviar(PONG, datos)
                continue
            if codigo == CLOSE:
                self.cerrar()
                raise ErrorDiscord(f"Discord cerró la conexión: {datos.get('message', datos)}")
            if datos.get("nonce") != nonce:
                continue
            if datos.get("evt") == "ERROR":
                error = datos.get("data") or {}
                raise ErrorDiscord(f"{error.get('message', 'error')} (código {error.get('code')})")
            return datos.get("data") or {}

    # --- autorización -----------------------------------------------------------
    def _pedir_token(self, campos: dict) -> dict:
        import httpx

        base = {"client_id": self.client_id, "client_secret": self.client_secret, **campos}
        r = httpx.post(f"{API}/oauth2/token", data=base, timeout=15)
        if r.status_code != 200 and campos.get("grant_type") == "authorization_code":
            # Algunas cuentas piden la misma dirección de redirección que figura en la app.
            r = httpx.post(f"{API}/oauth2/token", data={**base, "redirect_uri": self.redirect}, timeout=15)
        if r.status_code != 200:
            raise ErrorDiscord(f"Discord no dio el permiso (error {r.status_code}: {r.text[:200]})")
        token = r.json()
        token["vence"] = time.time() + int(token.get("expires_in", 604800)) - 300
        TOKEN.write_text(json.dumps(token), encoding="utf-8")
        return token

    def autorizar(self) -> None:
        """Primera vez: Discord muestra un cartel para aceptar. Guarda el token."""
        self.conectar()
        datos = self.comando("AUTHORIZE", {"client_id": self.client_id, "scopes": PERMISOS})
        self._pedir_token({"grant_type": "authorization_code", "code": datos["code"]})

    def _token(self) -> str:
        if not TOKEN.exists():
            raise ErrorDiscord("todavía no conectaste Discord: ejecutá py conectar_discord.py")
        token = json.loads(TOKEN.read_text(encoding="utf-8"))
        if time.time() > token.get("vence", 0) and token.get("refresh_token"):
            token = self._pedir_token({"grant_type": "refresh_token", "refresh_token": token["refresh_token"]})
        return token["access_token"]

    def listo(self) -> None:
        """Conectado y autenticado. Reintenta una vez si la conexión se cayó."""
        for intento in range(2):
            try:
                if self._tubo is None:
                    self.conectar()
                    self.comando("AUTHENTICATE", {"access_token": self._token()})
                return
            except (ErrorDiscord, OSError) as e:
                self.cerrar()
                if intento == 1 or "conectaste" in str(e):
                    raise ErrorDiscord(str(e)) from e

    def _con_reintento(self, funcion):
        try:
            self.listo()
            return funcion()
        except (OSError, ErrorDiscord) as e:
            if "código" in str(e):  # error real de Discord: no tiene sentido reintentar
                raise
            self.cerrar()
            self.listo()
            return funcion()

    # --- canales ------------------------------------------------------------------
    def canales_de_voz(self, refrescar: bool = False) -> list[dict]:
        """Todos tus canales de voz: [{id, nombre, servidor}] (se guarda 10 minutos)."""
        if self._canales and not refrescar and time.time() - self._canales_hora < 600:
            return self._canales

        def leer():
            canales = []
            for servidor in self.comando("GET_GUILDS").get("guilds", []):
                for canal in self.comando("GET_CHANNELS", {"guild_id": servidor["id"]}).get("channels", []):
                    if canal.get("type") in TIPOS_VOZ:
                        canales.append({"id": canal["id"], "nombre": canal["name"],
                                        "servidor": servidor["name"], "servidor_id": servidor["id"]})
            return canales

        self._canales = self._con_reintento(leer)
        self._canales_hora = time.time()
        return self._canales

    # --- elegir el canal correcto -------------------------------------------------
    def _historial(self) -> dict:
        try:
            return json.loads(HISTORIAL.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _anotar(self, canal: dict) -> None:
        h = self._historial()
        h[canal["id"]] = h.get(canal["id"], 0) + 1
        try:
            HISTORIAL.write_text(json.dumps(h), encoding="utf-8")
        except OSError:
            pass

    def canal_actual(self) -> dict | None:
        try:
            return self._con_reintento(lambda: self.comando("GET_SELECTED_VOICE_CHANNEL")) or None
        except ErrorDiscord:
            return None

    @staticmethod
    def _parecido(buscado: str, nombre: str) -> float:
        """Qué tan bien coincide el nombre dicho con el del canal (0 a 1)."""
        import difflib

        if not buscado or not nombre:
            return 0.0
        if buscado == nombre:
            return 1.0
        dichas = [p for p in buscado.split() if p not in RELLENO] or buscado.split()
        del_canal = set(nombre.split())
        if all(p in del_canal for p in dichas):
            return 0.9 - 0.02 * max(0, len(del_canal) - len(dichas))   # todas las palabras están
        if buscado in nombre or nombre in buscado:
            return 0.8
        return difflib.SequenceMatcher(None, buscado, nombre).ratio() * 0.85

    def candidatos(self, nombre: str, servidor: str = "", preferido: str = "") -> list[dict]:
        """Canales ordenados del más probable al menos probable."""
        canales = self.canales_de_voz()
        buscado = _normalizar(nombre)
        if servidor:
            en_servidor = [c for c in canales if self._parecido(_normalizar(servidor), _normalizar(c["servidor"])) >= 0.75]
            canales = en_servidor or canales
        actual = self.canal_actual() or {}
        historial = self._historial()
        resultado = []
        for c in canales:
            puntaje = self._parecido(buscado, _normalizar(c["nombre"]))
            if puntaje < 0.6:
                continue
            extra = 0.0
            if actual.get("guild_id") and actual.get("guild_id") == c.get("servidor_id"):
                extra += 0.06                                   # el servidor donde ya estás
            if preferido and _normalizar(preferido) in _normalizar(c["servidor"]):
                extra += 0.05                                   # el servidor preferido en Ajustes
            extra += min(0.04, 0.01 * historial.get(c["id"], 0))  # los que más usás
            resultado.append({**c, "puntaje": puntaje, "total": puntaje + extra})
        return sorted(resultado, key=lambda c: c["total"], reverse=True)

    def entrar(self, nombre: str, servidor: str = "", preferido: str = "") -> dict:
        opciones = self.candidatos(nombre, servidor, preferido)
        if not opciones:
            self.canales_de_voz(refrescar=True)  # por si creaste el canal hace poco
            opciones = self.candidatos(nombre, servidor, preferido)
        if not opciones:
            raise ErrorDiscord(f"no encontré ningún canal de voz llamado {nombre}")
        mejor = opciones[0]
        empatados = [o for o in opciones if o["puntaje"] >= mejor["puntaje"] - 0.001
                     and o["servidor"] != mejor["servidor"]]
        # Mismo nombre en varios servidores y nada que desempate: mejor preguntar.
        if empatados and not servidor and mejor["total"] - mejor["puntaje"] < 0.005:
            raise CanalAmbiguo(nombre, [mejor] + empatados[:3])
        self._con_reintento(lambda: self.comando("SELECT_VOICE_CHANNEL",
                                                 {"channel_id": mejor["id"], "force": True}))
        self._anotar(mejor)
        return mejor

    def salir(self) -> None:
        self._con_reintento(lambda: self.comando("SELECT_VOICE_CHANNEL", {"channel_id": None, "force": True}))

    # --- micrófono y auriculares ----------------------------------------------------
    def estado_voz(self) -> dict:
        return self._con_reintento(lambda: self.comando("GET_VOICE_SETTINGS"))

    def poner_voz(self, **ajustes) -> dict:
        return self._con_reintento(lambda: self.comando("SET_VOICE_SETTINGS", ajustes))
