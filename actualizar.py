"""
Actualizador de J.A.R.V.I.S.

    Doble clic en actualizar.bat   (o: py actualizar.py)

Baja la última versión desde GitHub y reemplaza los archivos del programa.
NUNCA toca tus datos: .env (tus claves), las sesiones de Spotify y Discord,
tus grabaciones ni nada que no venga en el repositorio. Si la versión nueva trae
opciones nuevas, las agrega a tu .env con su valor por defecto.

Antes de reemplazar guarda una copia de los archivos viejos en "respaldos".
"""

import datetime
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

CARPETA = Path(__file__).resolve().parent
ENV = CARPETA / ".env"
REPO_POR_DEFECTO = "ignacioabbate12/Jarvis"

# Lo que es tuyo y nunca se reemplaza ni se borra
PROTEGIDOS = {".env", ".spotify_token", ".discord_token", ".discord_historial.json", "jarvis.log",
              ".eco_aprendido.npz", ".recordatorios.json"}
CARPETAS_PROTEGIDAS = {"grabaciones", "pruebas_voz", "respaldos", "__pycache__", ".git"}


def leer_env() -> str:
    return ENV.read_text(encoding="utf-8") if ENV.exists() else ""


def valor_env(texto: str, clave: str) -> str:
    m = re.search(rf"^{clave}=(.*)$", texto, flags=re.M)
    return m.group(1).strip() if m else ""


def guardar_en_env(clave: str, valor: str) -> None:
    texto = leer_env()
    linea = f"{clave}={valor}"
    if re.search(rf"^{clave}=.*$", texto, flags=re.M):
        texto = re.sub(rf"^{clave}=.*$", lambda _: linea, texto, flags=re.M)
    else:
        texto = texto.rstrip() + "\n" + linea + "\n"
    ENV.write_text(texto, encoding="utf-8")


def repositorio() -> tuple[str, str]:
    """Devuelve (usuario/repo, rama). Si no está configurado, lo pregunta una vez."""
    texto = leer_env()
    repo = valor_env(texto, "JARVIS_REPO") or REPO_POR_DEFECTO
    rama = valor_env(texto, "JARVIS_RAMA")
    if not repo:
        print("¿De qué repositorio de GitHub se actualiza Jarvis?")
        print("Pegá el link, por ejemplo: https://github.com/usuario/jarvis")
        repo = input("> ").strip()
    m = re.search(r"github\.com[/:]([^/\s]+)/([^/\s#?]+)", repo) or re.fullmatch(r"([^/\s]+)/([^/\s]+)", repo)
    if not m:
        print("✗ Ese link no parece de GitHub.")
        raise SystemExit(1)
    repo = f"{m.group(1)}/{m.group(2).removesuffix('.git')}"
    if valor_env(texto, "JARVIS_REPO") != repo:
        guardar_en_env("JARVIS_REPO", repo)
    return repo, rama


def descargar(repo: str, rama: str) -> tuple[zipfile.ZipFile, str]:
    ramas = [rama] if rama else ["main", "master"]
    for r in ramas:
        url = f"https://codeload.github.com/{repo}/zip/refs/heads/{r}"
        try:
            print(f"Descargando {repo} ({r})...")
            pedido = urllib.request.Request(url, headers={"User-Agent": "Jarvis-actualizador"})
            with urllib.request.urlopen(pedido, timeout=60) as respuesta:
                return zipfile.ZipFile(io.BytesIO(respuesta.read())), r
        except urllib.error.HTTPError as e:
            if e.code == 404:
                continue
            raise
    print(f"✗ No encontré el repositorio {repo}. ¿Es público y el nombre está bien?")
    raise SystemExit(1)


def archivos_del_zip(zf: zipfile.ZipFile) -> dict[str, bytes]:
    """{ruta relativa: contenido} tomando como raíz la carpeta que tiene jarvis.py."""
    nombres = [n for n in zf.namelist() if not n.endswith("/")]
    principal = next((n for n in nombres if n.endswith("/jarvis.py") or n == "jarvis.py"), None)
    if principal is None:
        print("✗ El repositorio no tiene jarvis.py: no parece ser Jarvis.")
        raise SystemExit(1)
    raiz = principal[: -len("jarvis.py")]
    salida = {}
    for n in nombres:
        if n.startswith(raiz):
            relativa = n[len(raiz):]
            partes = Path(relativa).parts
            if not relativa or relativa in PROTEGIDOS or (partes and partes[0] in CARPETAS_PROTEGIDAS):
                continue
            if relativa.lower().endswith(".zip"):  # paquetes subidos al repo: no se copian
                continue
            salida[relativa] = zf.read(n)
    return salida


def huella(datos: bytes) -> str:
    # Ignora diferencias de fin de línea (Windows/Linux) al comparar.
    return hashlib.sha256(datos.replace(b"\r\n", b"\n")).hexdigest()


def agregar_opciones_nuevas(ejemplo: str) -> list[str]:
    """Agrega a .env las opciones de .env.example que todavía no tenías,
    con su comentario explicativo. Tus valores no se tocan."""
    actual = leer_env()
    if not actual:
        return []
    nuevas, bloque, comentarios = [], [], []
    for linea in ejemplo.splitlines():
        if linea.startswith("#"):
            comentarios.append(linea)
            continue
        m = re.match(r"^([A-Z0-9_]+)=", linea)
        if m and not re.search(rf"^{m.group(1)}=", actual, flags=re.M):
            bloque += comentarios + [linea]
            nuevas.append(m.group(1))
        if not linea.strip() or m:
            comentarios = []
    if bloque:
        fecha = datetime.date.today().isoformat()
        texto = actual.rstrip() + f"\n\n# --- Opciones nuevas (agregadas al actualizar, {fecha}) ---\n"
        ENV.write_text(texto + "\n".join(bloque) + "\n", encoding="utf-8")
    return nuevas


def cerrar_jarvis() -> bool:
    """Cierra Jarvis y los Ajustes si están abiertos (para poder reemplazar).
    Devuelve True si Jarvis estaba abierto (así se vuelve a abrir al final)."""
    try:
        import psutil
    except ImportError:
        return False
    cerrados, habia_jarvis = [], False
    for p in psutil.process_iter(["pid", "cmdline"]):
        linea = [str(a).lower() for a in (p.info.get("cmdline") or [])]
        if p.info["pid"] == os.getpid():
            continue
        if any(a.endswith(("jarvis.py", "ajustes.py")) for a in linea):
            habia_jarvis = habia_jarvis or any(a.endswith("jarvis.py") for a in linea)
            try:
                p.terminate()
                cerrados.append(p)
            except psutil.Error:
                pass
    if cerrados:
        psutil.wait_procs(cerrados, timeout=5)
    return habia_jarvis


def main() -> None:
    print("\n=== Actualizador de J.A.R.V.I.S. ===\n")
    repo, rama = repositorio()
    zf, rama = descargar(repo, rama)
    nuevos = archivos_del_zip(zf)

    cambios = [r for r, datos in nuevos.items()
               if not (CARPETA / r).exists() or huella((CARPETA / r).read_bytes()) != huella(datos)]
    version_vieja = (CARPETA / "version.txt").read_text(encoding="utf-8").strip() if (CARPETA / "version.txt").exists() else "?"
    version_nueva = nuevos.get("version.txt", b"?").decode("utf-8", "replace").strip()

    if not cambios:
        print(f"✓ Ya tenés la última versión ({version_vieja}). No hay nada para actualizar.")
        return

    print(f"\nVersión instalada: {version_vieja}  ->  nueva: {version_nueva}")
    print(f"Archivos que cambian ({len(cambios)}):")
    for r in sorted(cambios):
        print(f"   · {r}{'  (nuevo)' if not (CARPETA / r).exists() else ''}")

    estaba_abierto = cerrar_jarvis()
    if estaba_abierto:
        print("\nCerré Jarvis para poder actualizarlo.")

    # Respaldo de lo que se va a reemplazar
    respaldo = CARPETA / "respaldos" / datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    requisitos_viejos = (CARPETA / "requirements.txt").read_bytes() if (CARPETA / "requirements.txt").exists() else b""
    for r in cambios:
        destino = CARPETA / r
        if destino.exists():
            copia = respaldo / r
            copia.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(destino, copia)
    # Se queda con los últimos 3 respaldos
    todos = sorted((CARPETA / "respaldos").glob("*")) if (CARPETA / "respaldos").exists() else []
    for viejo in todos[:-3]:
        shutil.rmtree(viejo, ignore_errors=True)

    # Reemplazo
    for r in cambios:
        destino = CARPETA / r
        destino.parent.mkdir(parents=True, exist_ok=True)
        for intento in range(5):
            try:
                destino.write_bytes(nuevos[r])
                break
            except PermissionError:
                time.sleep(1)  # algún archivo todavía en uso
        else:
            print(f"⚠ No pude reemplazar {r} (está en uso). Cerrá todo y volvé a actualizar.")
    print(f"\n✓ Archivos actualizados. Copia de los anteriores en: respaldos\\{respaldo.name}")

    # Opciones nuevas en .env (tus claves quedan como estaban)
    if ".env.example" in nuevos:
        agregadas = agregar_opciones_nuevas(nuevos[".env.example"].decode("utf-8"))
        if agregadas:
            print(f"✓ Agregué {len(agregadas)} opciones nuevas a tu .env: {', '.join(agregadas)}")
    print("✓ Tus claves y sesiones (Groq, Spotify, Discord) quedaron como estaban.")

    # Librerías nuevas
    if nuevos.get("requirements.txt", requisitos_viejos).replace(b"\r\n", b"\n") != requisitos_viejos.replace(b"\r\n", b"\n"):
        print("\nHay librerías nuevas. Instalando (puede tardar unos minutos)...")
        subprocess.run([sys.executable, "-m", "pip", "install", "--prefer-binary", "-r",
                        str(CARPETA / "requirements.txt")])

    if estaba_abierto:
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        subprocess.Popen([str(pythonw if pythonw.exists() else sys.executable), str(CARPETA / "jarvis.py")],
                         cwd=str(CARPETA))
        print("\n✓ Volví a abrir Jarvis.")
    print("\nListo. Jarvis está actualizado.")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        pass
    except Exception as e:  # noqa: BLE001
        print(f"\n✗ Algo falló: {e}")
        print("Tus archivos no se perdieron. Mandale una captura a quien te pasó Jarvis.")
    if sys.stdin and sys.stdin.isatty():
        input("\nApretá Enter para cerrar...")
