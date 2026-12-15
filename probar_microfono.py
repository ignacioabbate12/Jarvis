"""
Prueba del micrófono de Jarvis.

    py probar_microfono.py        -> lista los micrófonos y prueba el elegido
    py probar_microfono.py 3      -> prueba el micrófono número 3

Graba 5 segundos, te dice si el volumen está bien, te lo hace escuchar y
te muestra lo que entendió Jarvis.
"""

import sys
import time

import numpy as np
import sounddevice as sd

import jarvis

print("Micrófonos disponibles:\n")
predeterminado = sd.default.device[0]
for i, d in enumerate(sd.query_devices()):
    if d["max_input_channels"] > 0:
        api = sd.query_hostapis(d["hostapi"])["name"]
        marca = "  <- predeterminado" if i == predeterminado else ""
        print(f"  {i:>2}: {d['name']}  [{api}]{marca}")

if len(sys.argv) > 1:
    jarvis.MICROFONO = sys.argv[1]
elegido = jarvis.elegir_microfono()
nombre = sd.query_devices(elegido if elegido is not None else predeterminado)["name"]
print(f"\nVoy a probar: {nombre}")
input("Apretá Enter y decí algo como \"abrí Spotify y subí el volumen\"... ")

for n in (3, 2, 1):
    print(f"  {n}...", end=" ", flush=True)
    time.sleep(0.6)
print("¡HABLÁ!")
audio = sd.rec(5 * jarvis.FS, samplerate=jarvis.FS, channels=1, dtype="int16", device=elegido)
sd.wait()
audio = audio[:, 0].astype(np.float32) / 32768.0

pico = float(np.max(np.abs(audio)))
fondo = float(np.percentile(np.abs(audio), 20))
print(f"\nVolumen máximo: {pico:.2f}   Ruido de fondo: {fondo:.4f}")
if pico < 0.05:
    print("⚠ MUY BAJO. Subí el volumen del micrófono en Windows:")
    print("  Configuración > Sistema > Sonido > (tu micrófono) > Volumen de entrada al 80-100 %.")
elif pico > 0.98:
    print("⚠ SATURADO (se distorsiona). Bajá el volumen de entrada del micrófono a 60-70 %.")
else:
    print("✓ Volumen bien.")
if fondo > 0.02:
    print("⚠ Hay bastante ruido de fondo. Si Jarvis se activa solo, subí JARVIS_UMBRAL en .env.")

print("\nEscuchá cómo te oye Jarvis...")
sd.play(audio, jarvis.FS)
sd.wait()

print("\nTranscribiendo...")
print(f"Jarvis entendió: «{jarvis.transcribir(audio)}»")
print("\nSi este micrófono anda mal, probá otro: py probar_microfono.py <número>")
print("y cuando encuentres el bueno, poné su número en JARVIS_MICROFONO dentro de .env")
