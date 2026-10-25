from abc import ABC, abstractmethod
from typing import Iterator

from src.entidades.TramaAudiovisual import TramaAudiovisual


class ErrorTransporte(Exception):
    """Falla del transporte de medios.

    Indica que el flujo se perdio o nunca se establecio. El adaptador de
    streaming la captura para registrar la interrupcion y reintentar la
    suscripcion (SCRUM-508).
    """

    def __init__(self, mensaje: str, url: str = None, reintentable: bool = True):
        super().__init__(mensaje)
        self.__mensaje = mensaje
        self.__url = url
        self.__reintentable = reintentable

    @property
    def mensaje(self) -> str:
        return self.__mensaje

    @property
    def url(self) -> str:
        return self.__url

    @property
    def reintentable(self) -> bool:
        """True si tiene sentido intentar otra variante de decodificacion.

        Es False cuando la falla no depende de la forma de la salida, por ejemplo
        cuando el servidor no esta publicando: reintentar con otra variante solo
       eria atrasar la deteccion de la caida.
        """
        return self.__reintentable


class ITransporteAudiovisual(ABC):
    """Puerto de transporte de medios: abre el canal y entrega audio en vivo.

    Solo se trata la pista de audio incrustada en el video (el video se
    descarta en el transporte y nunca llega a Python).
    """

    @property
    @abstractmethod
    def nombre(self) -> str:
        """Nombre corto del transporte, usado en bitacora y diagnostico."""

    @property
    @abstractmethod
    def url(self) -> str:
        """URL de suscripcion efectivamente utilizada."""

    @property
    @abstractmethod
    def leyendoAudio(self) -> bool:
        pass

    @abstractmethod
    def abrir(self):
        """Establece la conexion con el servidor de streaming.

        Lanza ``ErrorTransporte`` si no se logra abrir el canal.
        """

    @abstractmethod
    def tramas(self) -> Iterator[TramaAudiovisual]:
        """Generador de tramas hasta que el flujo termina.

        Lanza ``ErrorTransporte`` si el flujo se pierde o deja de llegar datos,
        y simplemente termina si el transporte fue cerrado.
        """

    @abstractmethod
    def estaActivo(self) -> bool:
        pass

    @abstractmethod
    def cerrar(self):
        """Libera el canal y los recursos del sistema operativo."""
        pass

    def __enter__(self):
        self.abrir()
        return self

    def __exit__(self, excepcion, valor, traza):
        self.cerrar()
        return False