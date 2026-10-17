import os
from datetime import datetime
from collections.abc import Iterable, Iterator
import numpy as np

from Dominio.Filtros.filtro import Filtro
from entidades.TramaAudiovisual import TramaAudiovisual
from entidades.AudioPreparado import AudioPreparado


def crearPrepararAudio(duracionVentanaSegundos: float = None,
                       muestreoObjetivo: int = AudioPreparado.MUESTREO_WHISPER):
    return PrepararAudio(
        duracionVentanaSegundos=duracionVentanaSegundos,
        muestreoObjetivo=muestreoObjetivo,
    )


class PrepararAudio(Filtro):
    """Filtro que transforma el flujo de TramaAudiovisual en un bloque AudioPreparado
    listo para el modelo de transcripcion Whisper.

    Consume del generador vivo expuesto por ``ObtenerAudio.data`` hasta completar
    una ventana temporal (por defecto 5.0 segundos) sin cerrar el flujo de
    streaming, convierte los bytes PCM s16le (int16 little-endian) a un arreglo
    numpy float32 normalizado en [-1.0, 1.0], mezcla a mono si hubiera mas de un
    canal y remuestrea a 16000 Hz si fuese necesario.
    """

    DURACION_VENTANA_POR_DEFECTO = 5.0
    MUESTREO_OBJETIVO = 16000
    FACTOR_NORMALIZACION_S16LE = 32768.0

    def __init__(self, duracionVentanaSegundos: float = None,
                 muestreoObjetivo: int = MUESTREO_OBJETIVO):
        if duracionVentanaSegundos is None:
            duracionVentanaSegundos = self.__leerDuracionEntorno()
        self.__duracionVentana = max(0.1, float(duracionVentanaSegundos))
        self.__muestreoObjetivo = max(8000, int(muestreoObjetivo))
        self.__data: AudioPreparado = None

    @property
    def data(self) -> AudioPreparado:
        return self.__data

    @data.setter
    def data(self, valor: AudioPreparado):
        self.__data = valor

    @property
    def duracionVentana(self) -> float:
        return self.__duracionVentana

    def process(self, data) -> AudioPreparado:
        if data is None:
            self.__data = None
            return None

        # Si se pasa un objeto con .tramas() directamente, obtenemos su iterador
        if hasattr(data, "tramas") and callable(data.tramas):
            data = data.tramas()

        tramas = self.__recolectarVentana(data)
        if not tramas:
            self.__data = None
            return None

        primeraTrama = tramas[0]
        ultimaTrama = tramas[-1]

        nBox = primeraTrama.nBox
        muestreoOrigen = primeraTrama.muestreo or self.__muestreoObjetivo
        canalesOrigen = max(1, primeraTrama.canales or 1)
        tiempoInicio = primeraTrama.tiempo
        tiempoFin = ultimaTrama.tiempo + ultimaTrama.duracionAudio
        fechaInicio = datetime.now()

        bufferBytes = b"".join(t.audio for t in tramas if t.hayAudio)
        if not bufferBytes:
            self.__data = None
            return None

        audioFloat32 = self.__convertirPcmS16leAFloat32(
            bufferBytes=bufferBytes,
            canales=canalesOrigen,
            muestreoOrigen=muestreoOrigen,
            muestreoDestino=self.__muestreoObjetivo,
        )

        self.__data = AudioPreparado(
            nBox=nBox,
            audio=audioFloat32,
            muestreo=self.__muestreoObjetivo,
            tiempoInicio=tiempoInicio,
            tiempoFin=tiempoFin,
            fechaInicio=fechaInicio,
            indiceInicial=primeraTrama.indice,
            indiceFinal=ultimaTrama.indice,
            cantidadTramas=len(tramas),
        )
        return self.__data

    def __recolectarVentana(self, fuente) -> list[TramaAudiovisual]:
        # Extrae tramas hasta cubrir ``duracionVentana`` segundos sin cerrar el iterador.
        if isinstance(fuente, TramaAudiovisual):
            return [fuente] if fuente.hayAudio else []

        if not isinstance(fuente, (Iterator, Iterable)):
            return []

        tramas: list[TramaAudiovisual] = []
        duracionAcumulada = 0.0

        for trama in fuente:
            if trama is None or not getattr(trama, "hayAudio", False):
                continue
            tramas.append(trama)
            duracionAcumulada += trama.duracionAudio
            if duracionAcumulada >= self.__duracionVentana:
                break

        return tramas

    def __convertirPcmS16leAFloat32(self, bufferBytes: bytes,
                                    canales: int,
                                    muestreoOrigen: int,
                                    muestreoDestino: int) -> np.ndarray:
        """Convierte bytes PCM s16le a un arreglo 1D float32 normalizado en [-1.0, 1.0]."""
        # Asegurar alineacion de 2 bytes por muestra (int16 little-endian)
        longitudValida = (len(bufferBytes) // 2) * 2
        if longitudValida == 0:
            return np.empty(0, dtype=np.float32)

        muestrasInt16 = np.frombuffer(bufferBytes[:longitudValida], dtype="<i2")
        audio = muestrasInt16.astype(np.float32) / self.FACTOR_NORMALIZACION_S16LE

        # Si viene en estereo o multicanal, promediar a mono (1 canal)
        if canales > 1:
            totalFrames = len(audio) // canales
            if totalFrames == 0:
                return np.empty(0, dtype=np.float32)
            audio = audio[:totalFrames * canales].reshape(totalFrames, canales).mean(axis=1)

        # Si el muestreo de entrada difiere de 16000 Hz, remuestrear linealmente
        if muestreoOrigen != muestreoDestino and len(audio) > 1:
            duracion = len(audio) / float(muestreoOrigen)
            muestrasObjetivo = int(round(duracion * muestreoDestino))
            if muestrasObjetivo > 0:
                xOrigen = np.linspace(0.0, 1.0, num=len(audio), endpoint=False)
                xDestino = np.linspace(0.0, 1.0, num=muestrasObjetivo, endpoint=False)
                audio = np.interp(xDestino, xOrigen, audio).astype(np.float32)

        return np.clip(audio, -1.0, 1.0).astype(np.float32, copy=False)

    @staticmethod
    def __leerDuracionEntorno() -> float:
        valor = os.getenv("AUDIO_VENTANA_SEGUNDOS")
        if valor is None:
            return PrepararAudio.DURACION_VENTANA_POR_DEFECTO
        try:
            return float(valor.strip())
        except ValueError:
            return PrepararAudio.DURACION_VENTANA_POR_DEFECTO

PreparacionAudio = PrepararAudio