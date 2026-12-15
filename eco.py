"""
Cancelación de eco acústico para Jarvis.

Cuando Jarvis habla por los parlantes, el micrófono también lo escucha. Como
Jarvis sabe exactamente qué audio está reproduciendo, puede "restar" su propia
voz de lo que capta el micrófono, igual que hacen las apps de videollamadas.

Cómo funciona:
1. Retardo: estima cuánto tarda el sonido en ir del parlante al micrófono
   (correlación cruzada GCC-PHAT).
2. Filtro adaptativo (NLMS por bloques en frecuencia, particionado): aprende
   cómo suena la voz de Jarvis después de rebotar en tu cuarto y la resta.
3. Supresor de eco residual: atenúa lo poquito que el filtro no logró sacar.

Solo usa numpy.
"""

import threading
from pathlib import Path

import numpy as np

APRENDIDO = Path(__file__).with_name(".eco_aprendido.npz")  # lo que aprendió de tu cuarto

FS = 16000


def a_16k(audio: np.ndarray, frecuencia: int) -> np.ndarray:
    """Convierte audio a 16 kHz (la voz de Jarvis sale a 24 kHz)."""
    audio = np.asarray(audio, dtype=np.float32)
    if frecuencia == FS:
        return audio
    if frecuencia == 24000:  # x2 y /3 con un filtro pasa-bajos en el medio
        arriba = np.zeros(len(audio) * 2, np.float32)
        arriba[::2] = audio * 2
        n = np.arange(-48, 49)
        corte = 7600 / 48000
        filtro = (2 * corte * np.sinc(2 * corte * n) * np.hamming(len(n))).astype(np.float32)
        return np.convolve(arriba, filtro, mode="same")[::3].astype(np.float32)
    largo = int(len(audio) * FS / frecuencia)
    return np.interp(np.linspace(0, len(audio) - 1, largo), np.arange(len(audio)), audio).astype(np.float32)


def estimar_retardo(mic: np.ndarray, ref: np.ndarray, maximo: int) -> tuple[int, float]:
    """Cuántas muestras llega atrasado `ref` en `mic` (GCC-PHAT) y qué tan
    clara es la estimación (pico / promedio)."""
    n = 1 << (len(mic) + len(ref)).bit_length()
    M, R = np.fft.rfft(mic, n), np.fft.rfft(ref, n)
    cruz = M * np.conj(R)
    cruz /= np.abs(cruz) + 1e-9
    correlacion = np.fft.irfft(cruz, n)[: maximo + 1]
    pico = int(np.argmax(np.abs(correlacion)))
    claridad = float(np.abs(correlacion[pico]) / (np.mean(np.abs(correlacion)) + 1e-9))
    return pico, claridad


class FiltroEco:
    """NLMS por bloques en frecuencia, particionado (PBFDAF), + supresor residual."""

    def __init__(self, bloque: int = 480, particiones: int = 10, paso: float = 0.35) -> None:
        self.B, self.P, self.mu = bloque, particiones, paso
        self.N = 2 * bloque
        bins = self.N // 2 + 1
        self.W = np.zeros((self.P, bins), np.complex128)   # el "eco aprendido"
        self.X = np.zeros((self.P, bins), np.complex128)   # historia de la referencia
        self.x_previo = np.zeros(bloque)
        self.potencia = np.full(bins, 1e-3)
        self.mic_pot = 1e-9   # potencia del micrófono (suavizada)
        self.e_pot = 1e-9     # potencia después de restar el eco (suavizada)
        self.e_base = 1e-9    # eco residual "normal" cuando solo habla Jarvis
        self.salida_base = 1e-9  # lo que queda al final (después del supresor), sin que hables vos

    def reiniciar(self) -> None:
        self.W[:] = 0
        self.X[:] = 0
        self.x_previo[:] = 0

    def procesar(self, mic: np.ndarray, ref: np.ndarray) -> np.ndarray:
        B = self.B
        mic = mic.astype(np.float64)
        ref = ref.astype(np.float64)
        # Historia de la referencia en frecuencia (bloque actual primero)
        self.X = np.roll(self.X, 1, axis=0)
        self.X[0] = np.fft.rfft(np.concatenate([self.x_previo, ref]))
        self.x_previo = ref
        # Eco estimado y error (= mic sin eco)
        Y = np.sum(self.W * self.X, axis=0)
        y = np.fft.irfft(Y, self.N)[B:]
        e = mic - y
        E = np.fft.rfft(np.concatenate([np.zeros(B), e]))

        # Adaptación. Si de golpe el error crece mucho respecto de lo normal, es
        # porque VOS estás hablando ("doble habla"): ahí casi no se adapta, para
        # no aprender tu voz como si fuera eco. Solo se activa cuando el filtro
        # ya aprendió (si no, se frenaría a sí mismo al arrancar).
        self.potencia = 0.85 * self.potencia + 0.15 * np.sum(np.abs(self.X) ** 2, axis=0) / self.P
        e_inst, mic_inst = float(np.mean(e ** 2)), float(np.mean(mic ** 2))
        self.mic_pot = 0.9 * self.mic_pot + 0.1 * mic_inst
        self.e_pot = 0.9 * self.e_pot + 0.1 * e_inst
        ref_pot = float(np.mean(ref ** 2))
        doble_habla = False
        if ref_pot > 1e-7:
            convergido = self.mic_pot > 3 * self.e_pot
            doble_habla = convergido and e_inst > 4 * self.e_base + 1e-8
            if not doble_habla:
                self.e_base = 0.95 * self.e_base + 0.05 * e_inst
            mu = self.mu * (0.03 if doble_habla else 1.0)
            gradiente = mu * np.conj(self.X) * E / (self.potencia * self.P + 1e-6)
            g = np.fft.irfft(gradiente, self.N, axis=1)
            g[:, B:] = 0                                    # restricción de gradiente
            self.W += np.fft.rfft(g, axis=1)

        # Supresor de eco residual: atenúa las frecuencias dominadas por el eco
        Yb = np.fft.rfft(np.concatenate([np.zeros(B), y]))
        ganancia = 1.0 - 1.6 * (np.abs(Yb) ** 2) / (np.abs(E) ** 2 + 1e-9)
        ganancia = np.clip(ganancia, 0.08, 1.0)
        salida = np.fft.irfft(E * ganancia, self.N)[B:]
        if ref_pot > 1e-7 and not doble_habla:
            self.salida_base = 0.95 * self.salida_base + 0.05 * float(np.mean(salida ** 2))
        return salida.astype(np.float32)


class CanceladorEco:
    """Lleva la cuenta de qué reprodujo Jarvis y cuándo, y limpia cada cuadro
    del micrófono restándole el eco."""

    def __init__(self, bloque: int = 480) -> None:
        self.B = bloque
        self.filtro = FiltroEco(bloque)
        self.lock = threading.Lock()
        self.segmentos: list[tuple[int, np.ndarray]] = []   # (índice de mic donde empieza, audio 16k)
        self.retardo = int(0.12 * FS)                       # se corrige solo
        self.retardo_medido = False
        self._mic_cal: list[np.ndarray] = []
        self._ref_cal: list[np.ndarray] = []
        self.ultimo_indice = 0
        self.cargar()

    # --- recordar lo aprendido entre sesiones ---
    def guardar(self) -> None:
        f = self.filtro
        if f.mic_pot > 3 * f.e_pot:  # solo si ya aprendió algo útil
            try:
                np.savez(APRENDIDO, W=f.W, retardo=self.retardo, e_base=f.e_base, salida_base=f.salida_base)
            except OSError:
                pass

    def cargar(self) -> None:
        try:
            datos = np.load(APRENDIDO)
            if datos["W"].shape == self.filtro.W.shape:
                self.filtro.W = datos["W"]
                self.retardo = int(datos["retardo"])
                self.filtro.e_base = float(datos["e_base"])
                self.filtro.salida_base = float(datos.get("salida_base", datos["e_base"]))
                # Arranca "ya aprendido": así detecta enseguida cuando vos hablás encima.
                self.filtro.e_pot = self.filtro.e_base
                self.filtro.mic_pot = self.filtro.e_base * 10
                self.retardo_medido = True
        except (OSError, KeyError, ValueError):
            pass

    def residuo(self) -> float:
        """Volumen típico del eco que queda después de restar (en la escala del micrófono)."""
        return float(np.sqrt(max(self.filtro.salida_base, 0.0))) * 32768.0

    # --- lo que suena ---
    def registrar(self, audio: np.ndarray, frecuencia: int, indice_mic: int) -> None:
        """Jarvis empezó a reproducir `audio` cuando el micrófono iba por `indice_mic`."""
        with self.lock:
            self.segmentos.append((int(indice_mic), a_16k(audio, frecuencia)))
            # se descartan los que ya terminaron hace rato
            self.segmentos = [(i, a) for i, a in self.segmentos if i + len(a) + FS * 2 > self.ultimo_indice]

    def activo(self, indice: int) -> bool:
        """¿Hay (o hubo hace poco) voz de Jarvis que pueda estar en este cuadro?"""
        with self.lock:
            return any(i - FS // 10 <= indice - self.retardo <= i + len(a) + int(0.4 * FS)
                       for i, a in self.segmentos)

    def _referencia(self, desde: int) -> np.ndarray:
        ref = np.zeros(self.B, np.float32)
        with self.lock:
            for inicio, audio in self.segmentos:
                a, b = max(desde, inicio), min(desde + self.B, inicio + len(audio))
                if a < b:
                    ref[a - desde:b - desde] += audio[a - inicio:b - inicio]
        return ref

    # --- limpiar el micrófono ---
    def limpiar(self, indice: int, cuadro_int16: np.ndarray) -> np.ndarray:
        self.ultimo_indice = indice
        if len(cuadro_int16) != self.B or not self.activo(indice):
            return cuadro_int16
        mic = cuadro_int16.astype(np.float32) / 32768.0
        ref = self._referencia(indice - self.retardo)
        self._calibrar(indice, mic)
        limpio = self.filtro.procesar(mic, ref)
        return np.clip(limpio * 32768.0, -32768, 32767).astype(np.int16)

    def _calibrar(self, indice: int, mic: np.ndarray) -> None:
        """Junta ~1,5 s de mic y referencia sin desfasar y mide el retardo real."""
        if self.retardo_medido and self._mic_cal == [] and getattr(self, "_verificado", False):
            return
        self._mic_cal.append(mic.copy())
        self._ref_cal.append(self._referencia(indice))
        if len(self._mic_cal) * self.B < int(1.5 * FS):
            return
        m, r = np.concatenate(self._mic_cal), np.concatenate(self._ref_cal)
        self._mic_cal, self._ref_cal = [], []
        if float(np.mean(r ** 2)) < 1e-6:
            return
        retardo, claridad = estimar_retardo(m, r, int(0.5 * FS))
        if claridad > 8:
            nuevo = max(0, retardo - int(0.01 * FS))  # un margen hacia atrás
            if abs(nuevo - self.retardo) > int(0.005 * FS):
                self.filtro.reiniciar()
            self.retardo = nuevo
            self.retardo_medido = True
            self._verificado = True
            print(f"  [eco] Retardo parlante→micrófono: {retardo / FS * 1000:.0f} ms")
