import numpy as np
import librosa

from src.Dominio.Filtros.filtro import Filtro
from src.entidades.TramaAudiovisual import TramaAudiovisual
from src.entidades.AudioPreparado import AudioPreparado

FMIN_HZ = 60.0
FMAX_HZ = 500.0
MIN_TRAMAS_VOZ = 20
VENTANA_LPC_S = 0.025
MAX_ANCHO_BANDA_HZ = 400.0


def extraerParametrosAcusticos(audio, sr: int) -> dict:
    """Recibe audio mono (float, -1 a 1) con voz del paciente y devuelve F0, jitter y F1-F3.
    Los valores que no se pueden estimar quedan en None."""
    audio = np.asarray(audio, dtype=np.float32)
    resultado = {"f0Media": None, "f0Desviacion": None, "jitter": None,
                 "f1": None, "f2": None, "f3": None, "tramasVoz": 0}

    if audio.size < sr // 2:
        return resultado

    salto = sr // 100
    largoTrama = int(0.064 * sr)
    f0, voz, _ = librosa.pyin(audio, fmin=FMIN_HZ, fmax=FMAX_HZ, sr=sr,
                              frame_length=largoTrama, hop_length=salto)
    validas = voz & ~np.isnan(f0)
    resultado["tramasVoz"] = int(validas.sum())
    if validas.sum() < MIN_TRAMAS_VOZ:
        return resultado

    resultado["f0Media"] = float(np.mean(f0[validas]))
    resultado["f0Desviacion"] = float(np.std(f0[validas]))

    # Jitter local aproximado: solo entre tramas con voz consecutivas
    periodos = np.where(validas, 1.0 / f0, np.nan)
    diferencias = np.abs(np.diff(periodos))
    diferencias = diferencias[~np.isnan(diferencias)]
    if diferencias.size:
        resultado["jitter"] = float(diferencias.mean() / np.nanmean(periodos))

    resultado["f1"], resultado["f2"], resultado["f3"] = _formantes(
        audio, sr, np.flatnonzero(validas), salto)
    return resultado


def _formantes(audio, sr: int, indicesVoz, salto: int):
    enfatizado = librosa.effects.preemphasis(audio)
    mitad = int(VENTANA_LPC_S * sr) // 2
    orden = 2 + sr // 1000
    ventana = np.hamming(2 * mitad)
    formantes = [[], [], []]

    for i in indicesVoz:
        centro = i * salto
        if centro - mitad < 0 or centro + mitad > enfatizado.size:
            continue
        trozo = enfatizado[centro - mitad:centro + mitad] * ventana
        if np.sum(trozo ** 2) < 1e-8:
            continue
        try:
            coeficientes = librosa.lpc(trozo, order=orden)
        except Exception:
            continue

        raices = np.roots(coeficientes)
        raices = raices[np.imag(raices) > 0]
        frecuencias = np.angle(raices) * sr / (2 * np.pi)
        anchos = -(sr / np.pi) * np.log(np.abs(raices))
        candidatas = np.sort(frecuencias[(frecuencias > 90) & (frecuencias < sr / 2 - 50)
                                         & (anchos < MAX_ANCHO_BANDA_HZ)])
        for k in range(min(3, candidatas.size)):
            formantes[k].append(candidatas[k])

    return [float(np.median(f)) if f else None for f in formantes]


class ParametrosAcusticos(Filtro):
    """Filtro que extrae los parámetros acústicos relevantes (F0, jitter y formantes F1-F3)
    del audio del paciente, SCRUM-411.

    ``process`` recibe la salida del filtro de audio: un iterador de ``TramaAudiovisual``
    (PCM s16le), una sola trama, bytes PCM s16le o un arreglo numpy en float. Si recibe un
    iterador, lee solo ``segundosVentana`` de audio y deja el resto sin consumir.
    El resultado queda en ``data`` como diccionario; los valores que no se pudieron
    estimar son None.
    """

    def __init__(self, segundosVentana: float = 5.0, muestreo: int = 16000):
        self.__data = None
        self.__segundosVentana = segundosVentana
        self.__muestreo = muestreo

    def process(self, data):
        audio, muestreo = self.__leerAudio(data)
        if audio is None:
            self.__data = None
            return None
        self.__data = extraerParametrosAcusticos(audio, muestreo)
        return self.__data

    @property
    def data(self):
        return self.__data

    def __leerAudio(self, data):
        if data is None:
            return None, self.__muestreo
        if isinstance(data, AudioPreparado):
            if data.audio is None or len(data.audio) == 0:
                return None, data.muestreo
            return np.asarray(data.audio, dtype=np.float32), data.muestreo
        if isinstance(data, np.ndarray):
            return data.astype(np.float32), self.__muestreo
        if isinstance(data, (bytes, bytearray)):
            return self.__aFloat(bytes(data)), self.__muestreo

        tramas = [data] if isinstance(data, TramaAudiovisual) else data
        bloques = []
        duracion = 0.0
        muestreo = self.__muestreo
        for trama in tramas:
            if not trama.hayAudio:
                continue
            muestreo = trama.muestreo
            bloque = self.__aFloat(trama.audio, trama.canales)
            bloques.append(bloque)
            duracion += len(bloque) / muestreo
            if duracion >= self.__segundosVentana:
                break
        if not bloques:
            return None, muestreo
        return np.concatenate(bloques), muestreo

    @staticmethod
    def __aFloat(audio: bytes, canales: int = 1):
        audio = audio[:len(audio) // 2 * 2]
        muestras = np.frombuffer(audio, dtype="<i2").astype(np.float32) / 32768.0
        if canales > 1:
            muestras = muestras[:len(muestras) // canales * canales].reshape(-1, canales).mean(axis=1)
        return muestras