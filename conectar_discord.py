"""
Conecta Jarvis con tu Discord (se hace una sola vez).

    py conectar_discord.py

Discord tiene que estar abierto. Va a aparecer un cartel dentro de Discord
pidiendo permiso: tocá «Autorizar».
"""

import jarvis
from discord_rpc import DiscordRPC, ErrorDiscord

if not (jarvis.DISCORD_CLIENT_ID and jarvis.DISCORD_CLIENT_SECRET):
    print("Faltan el Client ID y el Client Secret de Discord.")
    print("Cargalos en Ajustes de Jarvis > Discord (ahí están los pasos para conseguirlos).")
    raise SystemExit(1)

rpc = DiscordRPC(jarvis.DISCORD_CLIENT_ID, jarvis.DISCORD_CLIENT_SECRET)
print("Conectando con Discord...")
try:
    rpc.conectar()
except ErrorDiscord as e:
    print(f"✗ {e}")
    print("Abrí Discord (la aplicación de escritorio, no la web) y probá de nuevo.")
    raise SystemExit(1)

print("➜ Mirá Discord: apareció un cartel pidiendo permiso. Tocá «Autorizar».")
try:
    rpc.autorizar()
except ErrorDiscord as e:
    print(f"\n✗ No se pudo autorizar: {e}")
    print("\nRevisá:")
    print("  · Que el Client ID y el Client Secret estén bien copiados.")
    print("  · Que en la app (portal de desarrolladores > OAuth2) figure el redirect http://localhost")
    print("  · Si dice que no tenés acceso: en la app, agregate como tester (App Testers).")
    raise SystemExit(1)

rpc.cerrar()
canales = rpc.canales_de_voz(refrescar=True)
print(f"\n✓ Conectado. Encontré {len(canales)} canales de voz en tus servidores, por ejemplo:")
for c in canales[:8]:
    print(f"   · {c['nombre']}  ({c['servidor']})")
print("\nListo. Ya podés decirle a Jarvis: «unime al canal General», «silenciá el micrófono»,")
print("«salí del canal».")
