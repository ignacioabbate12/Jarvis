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

[Instalación](#-instalación) · [Actualizar](#-actualizar) · [Qué puede hacer](#-qué-puede-hacer) · [Cómo se usa](#%EF%B8%8F-cómo-se-usa) · [Configuración](#%EF%B8%8F-configuración) · [Problemas comunes](#-problemas-comunes)

</div>

---

## ✨ Qué puede hacer

| | |
|---|---|
| 🎙️ **Se activa con la voz** | Decís *"Jarvis, wake up"* y te escucha. Si le hablás mientras responde, se calla y te escucha. Con parlantes, cancela su propio eco para no escucharse a sí mismo. |
| 🖥️ **Controla tu PC** | Abre y cierra programas, páginas y carpetas, sube o baja el volumen y ejecuta comandos (siempre te pide confirmación). |
| 🎵 **Spotify** | *"Poné Bohemian Rhapsody de Queen"*, tus playlists, pausar, siguiente, *"¿qué canción es esta?"* (necesita Premium). |
| 🎮 **Discord** | Silencia el micrófono y te une a tus canales de voz. |
| 🌐 **Navegador y web** | Pestañas, videos de YouTube directo, búsquedas en sitios, resumir la página que estás viendo e **investigaciones** con informe y fuentes. |
| ✍️ **Escribe por vos** | Dicta o redacta texto donde tengas el cursor, crea documentos (Word, texto, tablas) y toma notas. |
| 🪟 **Ventanas** | Minimiza, maximiza, trae adelante o cierra ventanas, pone YouTube en pantalla completa y las acomoda a un costado o en la otra pantalla. Encuentra pestañas aunque no estén a la vista. |
| ⏰ **Extras** | Recordatorios y temporizadores (con aviso por voz y notificación), clima, capturas de pantalla y trabajar con lo que copiaste. |
| 🧠 **Responde preguntas** | Le preguntás cualquier cosa y te contesta hablando (no te abre Google). Si es algo de hoy —precios, resultados, noticias— busca en internet antes de responder. Las acciones las resuelve una IA local y las preguntas, una IA más potente en la nube. |
| 🔵 **Orbe holográfica** | Flota sobre el escritorio y reacciona a tu voz y a la suya. Mientras jugás, se esconde. |
| 🗣️ **Voz y personalidad** | Voz natural, formal y con humor seco, estilo mayordomo de película. Te llama *"señor"* (se puede cambiar). |

---

## 🚀 Instalación

> **Necesitás:** Windows 10 u 11, un micrófono y, de preferencia, una placa de video con **8 GB de VRAM o más** (sin ella también anda, pero más lento).

### 1. Descargá el proyecto

Arriba en esta página: **Code ▸ Download ZIP** (o directo desde [este link](https://github.com/ignacioabbate12/Jarvis/archive/refs/heads/main.zip)). Descomprimilo donde quieras, por ejemplo en `C:\Jarvis`.

### 2. Ejecutá el instalador

Hacé doble clic en **`instalar.bat`**. Se encarga de todo:

- ✅ Instala **Python 3.12 de 64 bits**, si no lo tenés. En ese caso te pide que cierres la ventana y vuelvas a abrir `instalar.bat` una vez. Si ya tenés otro Python, no se toca: Jarvis usa el 3.12 por su cuenta.
- ✅ Instala **Ollama** (la IA local) y todas las librerías.
- ✅ Descarga el modelo de IA y crea los accesos directos **Jarvis** y **Ajustes de Jarvis** en el escritorio.
- ✅ Al final abre los **Ajustes**, donde pegás tus claves y elegís el color de la orbe.

### 3. Sacá tu clave gratis de Groq (recomendado)

Con esta clave, Jarvis **entiende mucho mejor tu voz** y responde mejor las preguntas.

1. Entrá a **[console.groq.com/keys](https://console.groq.com/keys)** y creá una cuenta (gratis, sin tarjeta).
2. Tocá **Create API Key** y copiá la clave (empieza con `gsk_`).
3. En **Ajustes ▸ Inteligencia**, pegala en *Clave de Groq* y tocá **Probar**.

### 4. ¡Listo!

La primera vez abrilo con **`iniciar_jarvis.bat`**, así ves si aparece algún error. Después usá el acceso directo del escritorio.

Cuando aparezca la orbe, decí **"Jarvis, wake up"** 🎉

---

## ⟳ Actualizar

Doble clic en **`actualizar.bat`** (o **Ajustes ▸ Sistema ▸ Buscar actualizaciones**).

- Baja la última versión de este repositorio y reemplaza **solo los archivos del programa**.
- **Tus claves, tus sesiones de Spotify y Discord y tus ajustes no se tocan.** Si la versión nueva trae opciones nuevas, se agregan solas a tu `.env`.
- Guarda una copia de los archivos anteriores en la carpeta `respaldos`, por si algo sale mal.
- Si Jarvis estaba abierto, lo cierra, actualiza y lo vuelve a abrir.

Ya viene configurado para actualizarse desde **[github.com/ignacioabbate12/Jarvis](https://github.com/ignacioabbate12/Jarvis)**.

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
| Preguntar | *"¿Qué es un agujero negro?"*, *"¿cuánto está el dólar hoy?"*, *"¿y cuánto mide?"* (recuerda de qué venían hablando). Para abrir Google, decí *"buscá en Google …"* |
| Navegador | *"Abrí una pestaña nueva"*, *"cerrá esta pestaña"*, *"volvé atrás"*, *"recargá la página"*, *"bajá la página"* |
| YouTube | *"Poné el tráiler de Dune 2 en YouTube"* (lo reproduce directo) |
| Buscar en un sitio | *"Buscá zapatillas en Mercado Libre"*, *"buscá en Wikipedia Alan Turing"*, *"buscá pizzerías en Google Maps"* |
| La página que estás viendo | *"Resumime esta página"*, *"¿qué dice esta página sobre el envío?"* |
| Escribir donde está el cursor | *"Escribí: hola, ¿cómo andás?"* (dictado) · *"escribí un mail a Juan diciendo que llego tarde"* (lo redacta) |
| Archivos y notas | *"Creá un documento Word con una lista de compras"*, *"anotá que tengo que comprar pilas"*, *"leeme mis notas"* |
| Investigar | *"Investigá cuál es la mejor placa de video calidad precio"* (te dice un resumen y abre un informe con fuentes) |
| Recordatorios | *"Recordame en 10 minutos sacar la pizza"*, *"poné un temporizador de 5 minutos"*, *"recordame a las 18:30 que tengo médico"* |
| Clima | *"¿Cómo está el clima?"*, *"¿va a llover mañana?"*, *"¿qué temperatura hace en Córdoba?"* |
| Captura | *"Sacá una captura de pantalla"* (se guarda en Imágenes/Jarvis y queda copiada) |
| Lo que copiaste | *"Leeme lo que copié"*, *"resumí lo que copié"*, *"traducí lo que copié al inglés"*, *"corregí lo que copié"* |
| Ventanas | *"Minimizá Spotify"*, *"pantalla completa de YouTube"*, *"ventana de Discord"*, *"mandá Chrome a la izquierda"*, *"pasá Spotify a la otra pantalla"*, *"minimizá todo"* |
| Cortarlo | Hablale encima mientras responde (o decí *"no, no, no"*) |
| Dormirlo | *"Dormite"* (o se duerme solo después de 20 segundos sin hablarle) |

**Otras formas de pedirle cosas:** mantené **F9** apretada y hablá, o hacé **clic derecho en la orbe ▸ Escribir un comando**.

**La orbe:** se arrastra con el mouse. Con doble clic mostrás u ocultás los textos. Con clic derecho abrís el menú (tamaño, textos, **cerrar Jarvis**).

---

## ⚙️ Configuración

Abrí **Ajustes de Jarvis** desde el escritorio (o hacé clic derecho en la orbe ▸ **Ajustes…**). Desde ahí cambiás todo sin tocar archivos:

| Sección | Qué podés cambiar |
|---|---|
| **General** | Cómo te llama, personalidad, tecla para hablar, tiempo despierto |
| **Orbe** | Color (con vista previa en vivo), tamaño, posición, textos |
| **Voz** | Voz, tono, ritmo, efecto de IA (con botón para probar) |
| **Micrófono** | Qué micrófono usar, sensibilidad, reconocimiento de voz |
| **Inteligencia** | Clave de Groq (con botón para probarla), modelos, modo juego |
| **Spotify** | Client ID y botón para conectar tu cuenta |
| **Discord** | Conexión directa, servidor preferido y atajos de respaldo |
| **Sistema** | Versión, tu ciudad (para el clima) y botón para actualizar |

Cuando termines, tocá **Guardar y reiniciar Jarvis**.

<details>
<summary><b>Para usuarios avanzados: el archivo <code>.env</code></b></summary>

<br>

Los Ajustes guardan todo en el archivo **`.env`**, que también se puede editar a mano. Lo más usado:

| Opción | Para qué sirve |
|---|---|
| `JARVIS_TRATAMIENTO` | Cómo te llama: `señor`, `jefe`, tu nombre… |
| `JARVIS_VOZ_NEURAL` | Otra voz: `es-ES-AlvaroNeural` (España), `es-AR-TomasNeural` (Argentina)… |
| `JARVIS_PERSONALIDAD` | `jarvis` (formal) o `normal` (informal) |
| `JARVIS_TECLA` | Tecla para hablar (por defecto `f9`) |
| `JARVIS_MICROFONO` | Qué micrófono usar (ver `py probar_microfono.py`) |
| `OLLAMA_MODEL` | El modelo de IA local |
| `JARVIS_TAM_ORBE` | Tamaño de la orbe (`1` = normal) |
| `JARVIS_COLOR_ORBE` | Color de la orbe (`#50dcff`) |
| `JARVIS_CIUDAD` | Tu ciudad, para el clima |

</details>

<details>
<summary><b>🎵 Configurar Spotify (necesita Premium)</b></summary>

<br>

1. Entrá a **[developer.spotify.com/dashboard](https://developer.spotify.com/dashboard)** e iniciá sesión.
2. Tocá **Create app** y completá:
   - **App name:** `Jarvis`
   - **Redirect URI:** `http://127.0.0.1:8888/callback` (y tocá **Add**)
   - Marcá **Web API** y guardá.
3. Entrá a la app ▸ **Settings** y copiá el **Client ID**.
4. En **Ajustes ▸ Spotify**, pegalo en *Client ID*.
5. Tocá **Guardar y conectar mi cuenta**, iniciá sesión en el navegador y aceptá.

Si aparece el error *"usuario no registrado"*: en tu app ▸ **User Management**, agregá tu nombre y el mail de tu cuenta de Spotify.

</details>

<details>
<summary><b>🎮 Configurar Discord</b></summary>

<br>

**Conexión directa (recomendada).** Jarvis controla tu Discord sin tocar la ventana: entra y sale de canales de voz, silencia o activa el micrófono y te ensordece, aunque estés jugando.

1. Entrá a **[discord.com/developers/applications](https://discord.com/developers/applications)** ▸ **New Application** (nombre: `Jarvis`).
2. En **OAuth2**: copiá el **Client ID**, tocá **Reset Secret** y copiá el **Client Secret**.
3. En **OAuth2 ▸ Redirects**, agregá `http://localhost` y guardá.
4. En **Ajustes de Jarvis ▸ Discord**, pegá los dos datos y tocá **Conectar mi Discord**.
5. En Discord aparece un cartel: tocá **Autorizar**.

Si un canal se llama igual en varios servidores, Jarvis elige el servidor donde ya estás o el que más usás; si no puede decidir, te pregunta *"¿en cuál?"*.

Decile: *"unime al canal General"*, *"unime al canal General del servidor Los Pibes"*, *"salí del canal"*, *"silenciá el micrófono"*, *"activá el micrófono"*, *"ensordeceme"*.

> Discord limita esta conexión a apps aprobadas o a sus testers. Como la app es tuya, normalmente funciona. Si al conectar dice que no tenés acceso, agregate como tester en la app.

**Respaldo (sin configurar nada).** Si no configurás la conexión directa, o si falla, Jarvis entra a los canales usando el buscador de Discord (`Ctrl + K`). Para silenciar, usa un atajo de teclado: Discord ▸ ⚙ **Ajustes de usuario** ▸ **Atajos de teclado** ▸ **Activar/desactivar silencio** con `Ctrl + Shift + M`.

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

- **Ollama** corre en tu placa de video: gratis y sin límites. Se abre solo cuando iniciás Jarvis y se cierra cuando lo cerrás, así no te ocupa memoria de la placa (se puede desactivar en Ajustes ▸ Inteligencia).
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
<summary><b>Se escucha a sí mismo por los parlantes</b></summary>

<br>

Jarvis trae **cancelación de eco**: resta su propia voz de lo que oye el micrófono, como las apps de videollamadas. La primera vez tarda una o dos respuestas en "aprender" tu cuarto, y después lo recuerda (en el archivo `.eco_aprendido.npz`).

Si aun así se corta solo:
- Subí un poco el **Umbral de activación** (Ajustes ▸ Micrófono).
- Bajá el volumen de los parlantes o alejá el micrófono de ellos.
- Si movés los parlantes o el micrófono, borrá `.eco_aprendido.npz` para que aprenda de nuevo.
- Con auriculares no hay eco: activá **Uso auriculares** (Ajustes ▸ General).

</details>

<details>
<summary><b>Responde lento</b></summary>

<br>

Mirá en la consola las líneas `[tiempos]`. Si `modelo` tarda más de 3 o 4 segundos, ejecutá `ollama ps`: tiene que decir `100% GPU`. Si dice CPU, actualizá el driver de tu placa de video.

</details>

<details>
<summary><b>Error "Failed to build 'av'" al instalar</b></summary>

<br>

Pasa con Python de 32 bits o con versiones especiales de Python: las librerías de voz no tienen paquetes listos para esas versiones. Volvé a abrir `instalar.bat` (la versión actual instala y usa Python 3.12 de 64 bits automáticamente). Para comprobar qué Python tenés, ejecutá `py -0p`.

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
| `actualizar.bat` | Actualiza Jarvis desde GitHub sin tocar tus claves |
| `version.txt` | Versión instalada |
| `ajustes.py` | Ventana de ajustes |
| `iniciar_jarvis.bat` | Abre Jarvis mostrando la consola |
| `jarvis.py` | El programa principal |
| `interfaz.py` | La orbe |
| `configurar.py` | Asistente de configuración |
| `conectar_spotify.py` | Conecta tu cuenta de Spotify (una vez) |
| `conectar_discord.py` | Conecta tu Discord (una vez) |
| `discord_rpc.py` | Conexión directa con Discord |
| `eco.py` | Cancelación de eco (para usar con parlantes) |
| `habilidades.py` | Navegador, ventanas, archivos, escritura, investigaciones, recordatorios, clima, capturas |
| `probar_microfono.py` | Prueba tu micrófono |
| `probar_voz.py` | Escuchá y compará voces |
| `.env.example` | Configuración de ejemplo |

> 🔒 **Nunca subas ni compartas tu archivo `.env`, `.spotify_token` ni `.discord_token`**: tienen tus claves y tu sesión. El `.gitignore` ya los excluye.

---

<div align="center">

Proyecto personal sin fines comerciales. Inspirado en J.A.R.V.I.S. de las películas de Marvel; no está afiliado a Marvel ni a Disney.

</div>
