"""
Prueba de voces de Jarvis: hace sonar cada voz con el tono y el efecto que
tenés en .env, y guarda cada una como WAV en la carpeta "pruebas_voz".

Uso:
    py probar_voz.py                    -> compara varias voces
    py probar_voz.py es-ES-AlvaroNeural -> prueba solo esa voz
"""

import sys
import wave
from pathlib import Path

import numpy as np
import sounddevice as sd

import jarvis

FRASE = ("Buenas tardes, señor. Todos los sistemas están en línea. "
         "Me tomé la libertad de abrir Spotify; supuse que hoy sería un día largo.")

VOCES = sys.argv[1:] or [
    "es-MX-JorgeNeural",   # México
    "es-ES-AlvaroNeural",  # España
    "es-US-AlonsoNeural",  # neutro
    "es-AR-TomasNeural",   # Argentina
    "es-CO-GonzaloNeural", # Colombia
]

carpeta = Path(__file__).with_name("pruebas_voz")
carpeta.mkdir(exist_ok=True)
print(f"Tono: {jarvis.VOZ_TONO}  Ritmo: {jarvis.VOZ_RITMO}  Efecto: {'sí' if jarvis.EFECTO else 'no'}\n")

for voz in VOCES:
    jarvis.VOZ_NEURAL = voz
    try:
        audio = jarvis._sintetizar_neural(FRASE)
    except Exception as e:  # noqa: BLE001
        print(f"{voz}: no se pudo generar ({e})")
        continue
    if jarvis.EFECTO:
        audio = jarvis._efecto_ia(audio)
    archivo = carpeta / f"{voz}.wav"
    with wave.open(str(archivo), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(jarvis.SR_VOZ)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
    print(f"▶ {voz}")
    sd.play(audio, jarvis.SR_VOZ)
    sd.wait()

print(f"\nListo. Los audios quedaron en: {carpeta}")
print("Para usar una, poné su nombre en JARVIS_VOZ_NEURAL dentro de .env")
