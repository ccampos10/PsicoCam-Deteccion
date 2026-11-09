import numpy as np
import soundfile as sf

from src.Dominio.debug import Debug

class GrabadorAudio:
    """Guarda en un WAV el audio de cada AudioPreparado hasta reunir un mínimo."""

    def __init__(self, ruta="captura_prepararAudio.wav",
                 minimo_segundos=60.0, rellenar_huecos=False):
        self.ruta = ruta
        self.minimo = minimo_segundos
        self.rellenar = rellenar_huecos
        self._archivo = None
        self._sr = None
        self._ultimo_fin = None
        self.segundos_audio = 0.0     # solo audio real, sin relleno
        self.ventanas = 0

    @property
    def completo(self):
        return self.segundos_audio >= self.minimo

    def agregarPitido(self, duracion=0.2, frecuenciaHz=1000.0, amplitud=0.3):
        """Escribe un pitido en el WAV como marca. No cuenta como audio real
        ni altera el cálculo de huecos entre ventanas."""
        if self._archivo is None:
            return  # aún no se conoce el muestreo: se abre con la primera ventana
        self._archivo.write(generarPitido(duracion, frecuenciaHz, self._sr, amplitud))
        self._archivo.flush()

    def agregar(self, ap):
        """ap = prepararAudio.data (AudioPreparado). Ignora None o vacío."""
        audio = getattr(ap, "audio", None)
        if not isinstance(audio, np.ndarray) or audio.size == 0:
            return
        audio = audio.astype(np.float32, copy=False).reshape(-1)

        if self._archivo is None:
            self._sr = int(ap.muestreo)
            self._archivo = sf.SoundFile(self.ruta, mode="w", samplerate=self._sr,
                                         channels=1, subtype="PCM_16")

        # Hueco respecto a la ventana anterior (PrepararAudio descarta tramas)
        hueco = 0.0
        if self._ultimo_fin is not None:
            hueco = ap.tiempoInicio - self._ultimo_fin
            if self.rellenar and hueco > 0.05:
                self._archivo.write(np.zeros(int(hueco * self._sr), dtype=np.float32))

        self._archivo.write(audio)
        self._archivo.flush()          # el WAV queda reproducible aunque se corte el proceso
        self._ultimo_fin = ap.tiempoFin

        self.ventanas += 1
        self.segundos_audio += len(audio) / self._sr
        rms = float(np.sqrt(np.mean(audio ** 2)))
        #Debug.info("Grabador", f"#{self.ventanas} dur={len(audio) / self._sr:.2f}s hueco={hueco:+.2f}s rms={rms:.4f} pico={np.abs(audio).max():.3f} total={self.segundos_audio:.1f}/{self.minimo:.0f}s")

    def cerrar(self):
        if self._archivo is not None:
            self._archivo.close()
            self._archivo = None
            Debug.info("Grabador", f"guardado: {self.ruta} ({self.segundos_audio:.1f}s de audio)", Debug.success())


import numpy as np
def generarPitido(duracionSegundos: float = 0.2,
                  frecuenciaHz: float = 1000.0,
                  muestreo: int = 16000,
                  amplitud: float = 0.5,
                  duracionRampaSegundos: float = 0.01) -> np.ndarray:
    """Genera un tono senoidal mono float32 en [-1.0, 1.0], con el mismo formato
    que AudioPreparado.audio. La rampa de entrada y salida evita el 'clic' que
    produce un corte brusco de la onda."""
    nMuestras = int(round(duracionSegundos * muestreo))
    if nMuestras <= 0:
        return np.empty(0, dtype=np.float32)

    t = np.arange(nMuestras, dtype=np.float64) / muestreo
    pitido = amplitud * np.sin(2.0 * np.pi * frecuenciaHz * t)

    nRampa = min(int(duracionRampaSegundos * muestreo), nMuestras // 2)
    if nRampa > 0:
        rampa = np.linspace(0.0, 1.0, nRampa)
        pitido[:nRampa] *= rampa
        pitido[-nRampa:] *= rampa[::-1]

    return np.clip(pitido, -1.0, 1.0).astype(np.float32)