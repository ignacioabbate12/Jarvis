"""
Configuración inicial de Jarvis (la ejecuta instalar.bat).

- Crea el archivo .env a partir de .env.example.
- Pide las claves opcionales (Groq, Spotify).
- Descarga el modelo de Ollama.
- Crea el acceso directo "Jarvis" en el escritorio (y, si querés, al iniciar Windows).
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

CARPETA = Path(__file__).resolve().parent
ENV = CARPETA / ".env"
EJEMPLO = CARPETA / ".env.example"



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

def poner(texto: str, clave: str, valor: str) -> str:
    """Cambia CLAVE=... en el texto del .env (o la agrega al final)."""
    linea = f"{clave}={valor}"
    if re.search(rf"^{clave}=.*$", texto, flags=re.M):
        return re.sub(rf"^{clave}=.*$", lambda _: linea, texto, flags=re.M)
    return texto.rstrip() + "\n" + linea + "\n"


def leer(texto: str, clave: str) -> str:
    m = re.search(rf"^{clave}=(.*)$", texto, flags=re.M)
    return m.group(1).strip() if m else ""


def preguntar(pregunta: str, actual: str = "") -> str:
    extra = " (Enter para dejarlo como está)" if actual else " (Enter para saltear)"
    respuesta = input(f"{pregunta}{extra}: ").strip()
    return respuesta or actual


def si_no(pregunta: str, por_defecto: bool = True) -> bool:
    opciones = "S/n" if por_defecto else "s/N"
    r = input(f"{pregunta} [{opciones}]: ").strip().lower()
    return por_defecto if not r else r.startswith("s")


def ruta_ollama() -> str | None:
    encontrado = shutil.which("ollama")
    if encontrado:
        return encontrado
    posible = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
    return str(posible) if posible.exists() else None


def crear_acceso_directo(destino: Path, script_py: str = "jarvis.py") -> None:
    """Acceso directo que abre un script de Jarvis sin la consola negra."""
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    programa = str(pythonw if pythonw.exists() else sys.executable)
    script = (
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:DESTINO);"
        "$s.TargetPath=$env:PROGRAMA;$s.Arguments='\"' + $env:SCRIPT + '\"';"
        "$s.WorkingDirectory=$env:CARPETA;$s.Description='J.A.R.V.I.S.';$s.Save()"
    )
    entorno = dict(os.environ, DESTINO=str(destino), PROGRAMA=programa,
                   SCRIPT=str(CARPETA / script_py), CARPETA=str(CARPETA))
    subprocess.run(["powershell", "-NoProfile", "-Command", script], env=entorno, check=True)


def carpeta_especial(nombre: str) -> Path:
    salida = subprocess.run(
        ["powershell", "-NoProfile", "-Command", f"[Environment]::GetFolderPath('{nombre}')"],
        capture_output=True, text=True,
    ).stdout.strip()
    return Path(salida)


def main() -> None:
    print("\n=== Configuración de J.A.R.V.I.S. ===\n")
    if not ENV.exists():
        shutil.copy(EJEMPLO, ENV)
        print("Creé el archivo .env con la configuración por defecto.")
    modelo = leer(ENV.read_text(encoding="utf-8"), "OLLAMA_MODEL") or "qwen3.5:9b"

    ollama = ruta_ollama()
    if ollama:
        print(f"\nDescargando el cerebro local ({modelo}). La primera vez tarda varios minutos...")
        asegurar_servidor_ollama(ollama)
        subprocess.run([ollama, "pull", modelo])
    else:
        print("\n⚠ No encontré Ollama. Instalalo desde https://ollama.com/download y después")
        print("  tocá «Descargar» en Ajustes > Inteligencia.")

    if os.name == "nt":
        try:
            escritorio = carpeta_especial("Desktop")
            crear_acceso_directo(escritorio / "Jarvis.lnk")
            crear_acceso_directo(escritorio / "Ajustes de Jarvis.lnk", "ajustes.py")
            print("\n✓ Creé en el escritorio los accesos directos «Jarvis» y «Ajustes de Jarvis».")
            if si_no("¿Querés que Jarvis se abra solo al prender la PC?", por_defecto=False):
                crear_acceso_directo(carpeta_especial("Startup") / "Jarvis.lnk")
                print("✓ Jarvis se va a abrir al iniciar Windows.")
        except Exception as e:  # noqa: BLE001
            print(f"\n⚠ No pude crear los accesos directos ({e}).")

    print("\nAhora se abren los Ajustes: pegá tu clave de Groq (Inteligencia), elegí el color")
    print("de la orbe y, si tenés Premium, conectá Spotify. Después tocá «Guardar y reiniciar Jarvis».\n")
    subprocess.Popen([sys.executable, str(CARPETA / "ajustes.py")], cwd=str(CARPETA))


if __name__ == "__main__":
    main()
