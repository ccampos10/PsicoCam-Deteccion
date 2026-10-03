import threading
import time
from enum import Enum


class EstadoConexion(Enum):
    """Estado de la suscripcion de un box frente al servidor MediaMTX."""

    DESCONECTADO = "Desconectado"
    CONECTANDO = "Conectando"
    CONECTADO = "Conectado"
    RECONECTANDO = "Reconectando"
    DETENIDO = "Detenido"
    ERROR = "Error"


class EstadoBoxMediaMTX:
    """Foto del estado de la senal de un box clinico, para diagnostico y bitacora."""

    def __init__(self, nBox: int):
        self.__nBox = nBox
        self.__estado = EstadoConexion.DESCONECTADO
        self.__url = None
        self.__transporte = None
        self.__alternativa = False
        self.__intentos = 0
        self.__reconexiones = 0
        self.__caidas = 0
        self.__tramasVideo = 0
        self.__tramasAudio = 0
        self.__descartadas = 0
        self.__segundosRecepcion = 0.0
        self.__ultimoVideo = None
        self.__ultimoAudio = None
        self.__mensaje = None
        self.__bloqueo = threading.Lock()

    @property
    def nBox(self) -> int:
        return self.__nBox

    @property
    def estado(self) -> EstadoConexion:
        return self.__estado

    @property
    def url(self) -> str:
        return self.__url

    @property
    def usaProtocoloAlternativo(self) -> bool:
        """True cuando la senal se restablecio por el protocolo de respaldo (SRT -> RTSP)."""
        return self.__alternativa

    @property
    def transporte(self) -> str:
        return self.__transporte

    @property
    def intentos(self) -> int:
        """Intentos de conexion fallidos consecutivos."""
        return self.__intentos

    @property
    def reconexiones(self) -> int:
        """Veces que se restablecio la senal tras una perdida."""
        return self.__reconexiones

    @property
    def caidas(self) -> int:
        """Veces que se interrumpio el flujo de datos del box."""
        return self.__caidas

    @property
    def tramasVideo(self) -> int:
        return self.__tramasVideo

    @property
    def tramasAudio(self) -> int:
        return self.__tramasAudio

    @property
    def descartadas(self) -> int:
        """Tramas perdidas por saturacion del consumidor."""
        return self.__descartadas

    @property
    def segundosRecepcion(self) -> float:
        return self.__segundosRecepcion

    @property
    def ultimoVideo(self) -> float:
        return self.__ultimoVideo

    @property
    def ultimoAudio(self) -> float:
        return self.__ultimoAudio

    @property
    def mensaje(self) -> str:
        return self.__mensaje

    @property
    def segundosSinVideo(self) -> float:
        if self.__ultimoVideo is None:
            return None
        return time.time() - self.__ultimoVideo

    @property
    def segundosSinAudio(self) -> float:
        if self.__ultimoAudio is None:
            return None
        return time.time() - self.__ultimoAudio

    @property
    def recibirVideo(self) -> bool:
        return self.hayVideo

    @property
    def hayVideo(self) -> bool:
        return self.__tramasVideo > 0

    @property
    def hayAudio(self) -> bool:
        return self.__tramasAudio > 0

    def marcar(self, estado: EstadoConexion, mensaje: str = None):
        with self.__bloqueo:
            self.__estado = estado
            if mensaje is not None:
                self.__mensaje = mensaje

    def marcarConexion(self, url: str, transporte: str, alternativa: bool = False):
        with self.__bloqueo:
            self.__estado = EstadoConexion.CONECTADO
            self.__url = url
            self.__transporte = transporte
            self.__alternativa = alternativa
            self.__intentos = 0
            self.__mensaje = "senal activa"

    def marcarReconexion(self):
        with self.__bloqueo:
            self.__reconexiones += 1

    def marcarIntento(self, estado: EstadoConexion, mensaje: str = None):
        with self.__bloqueo:
            self.__estado = estado
            self.__intentos += 1
            if mensaje is not None:
                self.__mensaje = mensaje

    def marcarCaida(self, mensaje: str):
        with self.__bloqueo:
            self.__caidas += 1
            self.__mensaje = mensaje

    def marcarRecepcion(self, trama):
        ahora = time.time()
        with self.__bloqueo:
            if trama.hayVideo:
                self.__tramasVideo += 1
                self.__ultimoVideo = ahora
            if trama.hayAudio:
                self.__tramasAudio += 1
                self.__ultimoAudio = ahora
                self.__segundosRecepcion += trama.duracionAudio

    def marcarDescartadas(self, cantidad: int):
        with self.__bloqueo:
            self.__descartadas += cantidad

    @property
    def toJSON(self) -> str:
        return (f"{{ nBox: {self.__nBox}, estado: {self.__estado.value}, url: {self.__url}, "
                f"transporte: {self.__transporte}, alternativa: {self.__alternativa}, "
                f"intentos: {self.__intentos}, "
                f"reconexiones: {self.__reconexiones}, caidas: {self.__caidas}, "
                f"tramasVideo: {self.__tramasVideo}, tramasAudio: {self.__tramasAudio}, "
                f"descartadas: {self.__descartadas}, audioRecibido: {self.__segundosRecepcion:.1f}s, "
                f"mensaje: {self.__mensaje} }}")

    def __repr__(self) -> str:
        return f"EstadoBoxMediaMTX({self.toJSON})"