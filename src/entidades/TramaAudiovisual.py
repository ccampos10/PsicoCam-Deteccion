import time


class TramaAudiovisual:
    """Paquete de senal audiovisual en vivo entregado por el adaptador de streaming.

    Una trama puede contener solo video, solo audio o ambos. El audio se entrega
    como PCM entero de 16 bits little-endian, con la frecuencia de muestreo y la
    cantidad de canales indicados, formato listo para los motores de
    transcripcion de voz y para el analisis acustico.
    """

    BYTES_POR_MUESTRA = 2

    def __init__(self, nBox: int, imagen=None, audio: bytes = None,
                 muestreo: int = 16000, canales: int = 1,
                 tiempo: float = None, indice: int = 0):
        self.__nBox = nBox
        self.__imagen = imagen
        self.__audio = audio
        self.__muestreo = muestreo
        self.__canales = canales
        self.__tiempo = time.monotonic() if tiempo is None else tiempo
        self.__indice = indice

    @property
    def nBox(self) -> int:
        return self.__nBox

    @property
    def imagen(self):
        """Fotograma de video como arreglo numpy (HxWx3, BGR) o ``None``."""
        return self.__imagen

    @property
    def audio(self) -> bytes:
        """Bloque de audio PCM s16le o ``None`` si la trama solo trae video."""
        return self.__audio

    @property
    def muestreo(self) -> int:
        return self.__muestreo

    @property
    def canales(self) -> int:
        return self.__canales

    @property
    def tiempo(self) -> float:
        """Marca de tiempo monotona de recepcion de la trama."""
        return self.__tiempo

    @property
    def indice(self) -> int:
        return self.__indice

    @property
    def hayVideo(self) -> bool:
        return self.__imagen is not None

    @property
    def hayAudio(self) -> bool:
        return self.__audio is not None and len(self.__audio) > 0

    @property
    def numeroMuestras(self) -> int:
        if not self.hayAudio:
            return 0
        return len(self.__audio) // (self.BYTES_POR_MUESTRA * max(1, self.__canales))

    @property
    def duracionAudio(self) -> float:
        """Duracion del bloque de audio en segundos."""
        if not self.hayAudio or not self.__muestreo:
            return 0.0
        return self.numeroMuestras / float(self.__muestreo)

    @property
    def toJSON(self) -> str:
        return (f"{{ nBox: {self.__nBox}, indice: {self.__indice}, video: {self.hayVideo}, "
                f"audio: {self.hayAudio}, muestras: {self.numeroMuestras}, "
                f"muestreo: {self.__muestreo}, tiempo: {self.__tiempo:.3f} }}")

    def __repr__(self) -> str:
        return f"TramaAudiovisual({self.toJSON})"