"""
Conecta Jarvis con tu cuenta de Spotify (se hace una sola vez).

    py conectar_spotify.py

Se abre el navegador para que inicies sesión y aceptes los permisos.
Después Jarvis renueva la sesión solo.
"""

import jarvis

if not jarvis.SPOTIFY_CLIENT_ID:
    print("Falta SPOTIFY_CLIENT_ID en el archivo .env (mirá el paso a paso en el README).")
    raise SystemExit(1)

print("Se va a abrir el navegador: iniciá sesión en Spotify y tocá «Aceptar».")
sp = jarvis.cliente_spotify(iniciar_sesion=True)
yo = sp.current_user()
print(f"\n✓ Conectado como: {yo.get('display_name') or yo.get('id')}")
if yo.get("product") not in (None, "premium"):
    print("⚠ Tu cuenta no figura como Premium: reproducir y pausar no va a funcionar.")

dispositivos = sp.devices().get("devices", [])
if dispositivos:
    print("Spotify abiertos ahora:", ", ".join(d["name"] for d in dispositivos))
else:
    print("No hay ningún Spotify abierto ahora (no pasa nada: Jarvis lo abre cuando haga falta).")
print("\nListo. Ya podés decirle a Jarvis: «poné Bohemian Rhapsody de Queen».")
