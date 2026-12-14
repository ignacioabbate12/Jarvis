<div align="center">

<img src="docs/orbe.png" alt="Orbe de Jarvis" width="420">

# J.A.R.V.I.S.

**Tu asistente de voz para Windows, inspirado en la IA de las películas.**
Lo despertás con la voz, controla tu PC, pone música, te une a Discord y responde lo que le preguntes.

![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
![Ollama](https://img.shields.io/badge/IA%20local-Ollama-000000?logo=ollama&logoColor=white)
![Groq](https://img.shields.io/badge/IA%20en%20la%20nube-Groq-F55036)
![Idioma](https://img.shields.io/badge/idioma-espa%C3%B1ol-2ea44f)

[Instalación](#-instalación) · [Qué puede hacer](#-qué-puede-hacer) · [Cómo se usa](#%EF%B8%8F-cómo-se-usa) · [Configuración](#%EF%B8%8F-configuración) · [Problemas comunes](#-problemas-comunes)

</div>

---

## ✨ Qué puede hacer

| | |
|---|---|
| 🎙️ **Se activa con la voz** | Decís *"Jarvis, wake up"* y te escucha. Si le decís *"no, no, no"* mientras habla, se calla. |
| 🖥️ **Controla tu PC** | Abre y cierra programas, páginas y carpetas, sube o baja el volumen y ejecuta comandos (siempre te pide confirmación). |
| 🎵 **Spotify** | *"Poné Bohemian Rhapsody de Queen"*, tus playlists, pausar, siguiente, *"¿qué canción es esta?"* (necesita Premium). |
| 🎮 **Discord** | Silencia el micrófono y te une a tus canales de voz. |
| 🧠 **Responde preguntas** | Las acciones las resuelve una IA local (gratis, en tu PC) y las preguntas difíciles, una IA más potente en la nube. |
| 🔵 **Orbe holográfica** | Flota sobre el escritorio y reacciona a tu voz y a la suya. Mientras jugás, se esconde. |
| 🗣️ **Voz y personalidad** | Voz natural, formal y con humor seco, estilo mayordomo de película. Te llama *"señor"* (se puede cambiar). |

---

## 🚀 Instalación

> **Necesitás:** Windows 10 u 11, un micrófono y, de preferencia, una placa de video con **8 GB de VRAM o más** (sin ella también anda, pero más lento).

### 1. Descargá el proyecto

Arriba en esta página: **Code ▸ Download ZIP**. Descomprimilo donde quieras, por ejemplo en `C:\Jarvis`.

### 2. Ejecutá el instalador

Hacé doble clic en **`instalar.bat`**. Se encarga de todo:

- ✅ Instala **Python**, si no lo tenés. En ese caso te pide que cierres la ventana y vuelvas a abrir `instalar.bat` una vez.
- ✅ Instala **Ollama** (la IA local) y todas las librerías.
- ✅ Te hace unas preguntas: tu clave de Groq, Spotify y cómo querés que te llame.
- ✅ Descarga el modelo de IA y crea el acceso directo **Jarvis** en el escritorio.

### 3. Sacá tu clave gratis de Groq (recomendado)

Con esta clave, Jarvis **entiende mucho mejor tu voz** y responde mejor las preguntas.

1. Entrá a **[console.groq.com/keys](https://console.groq.com/keys)** y creá una cuenta (gratis, sin tarjeta).
2. Tocá **Create API Key** y copiá la clave (empieza con `gsk_`).
3. Pegala cuando el instalador te la pida.

### 4. ¡Listo!

La primera vez abrilo con **`iniciar_jarvis.bat`**, así ves si aparece algún error. Después usá el acceso directo del escritorio.

Cuando aparezca la orbe, decí **"Jarvis, wake up"** 🎉

---

## 🗣️ Cómo se usa

| Para… | Decí… |
|---|---|
| Despertarlo | *"Jarvis, wake up"* |
| Abrir algo | *"Abrí Spotify"*, *"abrí YouTube"*, *"abrí descargas"* |
| Cerrar algo | *"Cerrá Chrome"* |
| Volumen | *"Subí el volumen"*, *"poné el volumen al 30"*, *"silenciá"* |
| Buscar | *"Buscá recetas de empanadas"*, *"buscá en YouTube música lofi"* |
| Música | *"Poné Starman de David Bowie"*, *"pausá"*, *"siguiente"* |
| Discord | *"Silenciá el micrófono"*, *"unime al canal General"* |
| Preguntar | *"Explicame cómo funciona un agujero negro"* |
| Cortarlo | *"No, no, no"* (mientras habla) |
| Dormirlo | *"Dormite"* (o se duerme solo después de 20 segundos sin hablarle) |

**Otras formas de pedirle cosas:** mantené **F9** apretada y hablá, o hacé **clic derecho en la orbe ▸ Escribir un comando**.

**La orbe:** se arrastra con el mouse. Con doble clic mostrás u ocultás los textos. Con clic derecho abrís el menú (tamaño, textos, **cerrar Jarvis**).

---

## ⚙️ Configuración

Todo se ajusta en el archivo **`.env`**, que se abre con el Bloc de notas. Lo más usado:

| Opción | Para qué sirve |
|---|---|
| `JARVIS_TRATAMIENTO` | Cómo te llama: `señor`, `jefe`, tu nombre… |
| `JARVIS_VOZ_NEURAL` | Otra voz: `es-ES-AlvaroNeural` (España), `es-AR-TomasNeural` (Argentina)… |
| `JARVIS_PERSONALIDAD` | `jarvis` (formal) o `normal` (informal) |
| `JARVIS_TECLA` | Tecla para hablar (por defecto `f9`) |
| `JARVIS_MICROFONO` | Qué micrófono usar (ver `py probar_microfono.py`) |
| `OLLAMA_MODEL` | El modelo de IA local |
| `JARVIS_TAM_ORBE` | Tamaño de la orbe (`1` = normal) |

<details>
<summary><b>🎵 Configurar Spotify (necesita Premium)</b></summary>

<br>

1. Entrá a **[developer.spotify.com/dashboard](https://developer.spotify.com/dashboard)** e iniciá sesión.
2. Tocá **Create app** y completá:
   - **App name:** `Jarvis`
   - **Redirect URI:** `http://127.0.0.1:8888/callback` (y tocá **Add**)
   - Marcá **Web API** y guardá.
3. Entrá a la app ▸ **Settings** y copiá el **Client ID**.
4. Pegalo en `.env`, en `SPOTIFY_CLIENT_ID=`.
5. Ejecutá `py conectar_spotify.py`, iniciá sesión en el navegador y aceptá.

Si aparece el error *"usuario no registrado"*: en tu app ▸ **User Management**, agregá tu nombre y el mail de tu cuenta de Spotify.

</details>

<details>
<summary><b>🎮 Configurar Discord</b></summary>

<br>

Para **silenciar el micrófono** con la voz:

1. Discord ▸ ⚙ **Ajustes de usuario** ▸ **Atajos de teclado**.
2. **Añadir un atajo de teclado** ▸ Acción: **Activar/desactivar silencio** ▸ apretá `Ctrl + Shift + M`.
3. (Opcional) Otro atajo con **Activar/desactivar ensordecer** y `Ctrl + Shift + D`.

**Unirse a canales de voz** no necesita configuración: decí *"unime al canal General"*.

</details>

<details>
<summary><b>🎮 Modo juego</b></summary>

<br>

Cuando detecta un juego en pantalla completa, Jarvis **libera la memoria de tu placa de video** (pasa el modelo a la RAM) y **esconde la orbe**. Cuando cerrás el juego, vuelve todo solo.

Si un juego no se detecta, agregá el nombre de su proceso en `JARVIS_JUEGOS` dentro de `.env`. El nombre lo ves en el Administrador de tareas ▸ Detalles.

</details>

---

## 🧩 Cómo funciona

```
🎙️ Tu voz ─▶ Whisper (voz a texto) ─▶ ¿Pedido común? ──sí──▶ Acción instantánea
                                             │
                                             no
                                             ▼
                                Ollama (IA local, en tu PC) ──▶ Acciones en la PC
                                             │
                                  pregunta elaborada
                                             ▼
                                Groq (IA potente en la nube)
                                             │
🔊 Voz de Jarvis ◀── Voz neural + efecto ◀───┘
```

- **Ollama** corre en tu placa de video: gratis y sin límites.
- **Groq** (opcional) se usa para entender la voz y para las preguntas difíciles. Es gratis, con un límite diario muy amplio.
- Si no hay internet, Jarvis sigue funcionando con lo local.

---

## 🛠️ Problemas comunes

<details>
<summary><b>No me entiende bien / no se despierta</b></summary>

<br>

Ejecutá `py probar_microfono.py`. Te muestra tus micrófonos, graba 5 segundos, te avisa si el volumen está bajo o saturado y te dice qué entendió. Si otro micrófono anda mejor, poné su número en `JARVIS_MICROFONO`.

- Si **se activa solo con el ruido**, subí `JARVIS_UMBRAL` (por ejemplo a `4`).
- Si **no reacciona**, bajalo (por ejemplo a `2`).

</details>

<details>
<summary><b>Responde lento</b></summary>

<br>

Mirá en la consola las líneas `[tiempos]`. Si `modelo` tarda más de 3 o 4 segundos, ejecutá `ollama ps`: tiene que decir `100% GPU`. Si dice CPU, actualizá el driver de tu placa de video.

</details>

<details>
<summary><b>"python no se reconoce" o "pip no se reconoce"</b></summary>

<br>

Usá `py` en lugar de `python`: por ejemplo, `py jarvis.py` y `py -m pip install -r requirements.txt`.

</details>

<details>
<summary><b>La voz suena en inglés o robótica</b></summary>

<br>

La voz natural necesita internet. Sin conexión, Jarvis usa la voz de Windows. Para que esa voz sea en español, agregá una en **Configuración ▸ Hora e idioma ▸ Voz**.

</details>

<details>
<summary><b>La orbe aparece con un recuadro negro</b></summary>

<br>

Tu Windows no aceptó la transparencia y Jarvis entró en el modo de respaldo. Abrí Jarvis con `iniciar_jarvis.bat` y fijate qué error aparece en la consola.

</details>

---

## 📁 Archivos del proyecto

| Archivo | Qué es |
|---|---|
| `instalar.bat` | Instalador (doble clic) |
| `iniciar_jarvis.bat` | Abre Jarvis mostrando la consola |
| `jarvis.py` | El programa principal |
| `interfaz.py` | La orbe |
| `configurar.py` | Asistente de configuración |
| `conectar_spotify.py` | Conecta tu cuenta de Spotify (una vez) |
| `probar_microfono.py` | Prueba tu micrófono |
| `probar_voz.py` | Escuchá y compará voces |
| `.env.example` | Configuración de ejemplo |

> 🔒 **Nunca subas ni compartas tu archivo `.env` ni `.spotify_token`**: tienen tus claves y tu sesión. El `.gitignore` ya los excluye.

---

<div align="center">

Proyecto personal sin fines comerciales. Inspirado en J.A.R.V.I.S. de las películas de Marvel; no está afiliado a Marvel ni a Disney.

</div>
