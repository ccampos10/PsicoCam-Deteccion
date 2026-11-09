from typing import Optional
from .filtro import Filtro
from src.Interfaces.INotificacion import INotificacion
from src.entidades.Alerta import Alerta
from src.Adaptadores.CorreoAdaptador import CorreoAdaptador
from src.Dominio.configuracionCorreo import cargarConfiguracionCorreo


class FiltroNotificacion(Filtro):
    """Filtro encargado de enviar notificaciones al supervisor cuando se detecta una alerta (SCRUM-417)."""

    def __init__(self, registroBitacora = None, registroAlerta = None, notificador = None):
        self.__notificador = notificador if notificador is not None else CorreoAdaptador(cargarConfiguracionCorreo(), registroBitacora)
        self.__registroAlerta = registroAlerta
        self.__data = None
        if registroAlerta is None:
            raise Exception("Falta el adaptador de alertas.")

    def process(self, data: Optional[Alerta]):
        """Procesa el resultado del clasificador.
        
        Si data es una instancia de Alerta, delega el envio a traves de la interfaz INotificacion.
        """
        self.__data = data

        if isinstance(data, Alerta) and self.__notificador is not None:
            self.__registroAlerta.registrar(data)
            self.__notificador.send(data)

    @property
    def data(self):
        """Retorna el dato procesado (la alerta o None)."""
        return self.__data