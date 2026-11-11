from typing import Optional
from .filtro import Filtro
import os
from src.Interfaces.INotificacion import INotificacion
from src.entidades.Alerta import Alerta
from src.Adaptadores.CorreoAdaptador import CorreoAdaptador
from src.Adaptadores.ConfiguracionesMongo import ConfiguracionesMongo
from src.Dominio.configuracionCorreo import cargarConfiguracionCorreo


class FiltroNotificacion(Filtro):
    """Filtro encargado de enviar notificaciones al supervisor cuando se detecta una alerta (SCRUM-417)."""

    def __init__(self, registroBitacora = None, registroAlerta = None, notificador = None, configuracion = None):
        self.__notificador = notificador if notificador is not None else CorreoAdaptador(cargarConfiguracionCorreo(), registroBitacora)
        self.__registroAlerta = registroAlerta
        self.__configuracion = configuracion if configuracion is not None else ConfiguracionesMongo()
        self.__data = None
        if registroAlerta is None:
            raise Exception("Falta el adaptador de alertas.")

    def __determinarDestinatarios(self, alerta: Alerta) -> list:
        """Determina la lista de destinatarios a partir de la configuración en MongoDB."""
        destinatarios = []

        def agregar(correo):
            if correo and isinstance(correo, str) and correo.strip() and correo.strip() not in destinatarios:
                destinatarios.append(correo.strip())

        try:
            modo = self.__configuracion.obtenerModo()
        except Exception:
            modo = "asignado"

        try:
            incluir_admins = self.__configuracion.incluirAdministradores()
        except Exception:
            incluir_admins = False

        try:
            correo_respaldo = self.__configuracion.obtenerCorreoRespaldo()
        except Exception:
            correo_respaldo = None

        if modo == "todos":
            agregar(os.getenv("CORREO_TODOS", correo_respaldo))
        elif modo == "respaldo":
            agregar(correo_respaldo)
        else:
            agregar(correo_respaldo)

        if incluir_admins:
            agregar(correo_respaldo)

        return destinatarios

    def process(self, data: Optional[Alerta]):
        """Procesa el resultado del clasificador.
        
        Si data es una instancia de Alerta, delega el envio a traves de la interfaz INotificacion.
        """
        self.__data = data

        if isinstance(data, Alerta) and self.__notificador is not None:
            self.__registroAlerta.registrar(data)
            destinatarios = self.__determinarDestinatarios(data)
            for destinatario in destinatarios:
                if destinatario == data.supervisor:
                    self.__notificador.send(data)
                else:
                    alerta_destinatario = Alerta(
                        fecha=data.fecha,
                        nBox=data.nBox,
                        categoria=data.categoria,
                        nivel=data.nivel,
                        supervisor=destinatario,
                        fragmentoConversacion=data.fragmentoConversacion
                    )
                    self.__notificador.send(alerta_destinatario)

    @property
    def data(self):
        """Retorna el dato procesado (la alerta o None)."""
        return self.__data