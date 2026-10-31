from typing import Optional
from .filtro import Filtro
from Interfaces.INotificacion import INotificacion
from entidades.Alerta import Alerta


class FiltroNotificacion(Filtro):
    """Filtro encargado de enviar notificaciones al supervisor cuando se detecta una alerta (SCRUM-417)."""

    def __init__(self, notificador: Optional[INotificacion] = None):
        self.__notificador = notificador
        self.__data = None

    def process(self, data: Optional[Alerta]):
        """Procesa el resultado del clasificador.
        
        Si data es una instancia de Alerta, delega el envio a traves de la interfaz INotificacion.
        """
        self.__data = data

        if isinstance(data, Alerta) and self.__notificador is not None:
            self.__notificador.send(data)

    @property
    def data(self):
        """Retorna el dato procesado (la alerta o None)."""
        return self.__data