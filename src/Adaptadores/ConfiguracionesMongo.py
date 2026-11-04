import os
from pymongo import MongoClient

from src.Interfaces.IConfiguracion import IConfiguracion

# Consultar las configuraciones de preferencias de notificación por correo desde MongoDB.
class ConfiguracionesMongo(IConfiguracion):
    def __init__(self, cliente=None, uri=None, nombreBase=None, nombreColeccionNotificaciones=None, nombreColeccionContactoRespaldo=None):
        self.__uri = uri or os.getenv("MONGODB_URI")
        self.__nombreBase = nombreBase or os.getenv("MONGODB_DATABASE", "psicocam")
        self.__nombreColeccionNotificaciones = nombreColeccionNotificaciones or os.getenv("MONGODB_NOTIFICACIONES_COLLECTION", "notificaciones_correo")
        self.__nombreColeccionContactoRespaldo = nombreColeccionContactoRespaldo or os.getenv("MONGODB_CONTACTO_RESPALDO_COLLECTION", "contacto_respaldo")
        self.__cliente = cliente or self.__crearCliente()

    # Consulta el primer registro del documento de notificaciones_correo y devuelve el modo.
    def obtenerModo(self) -> str:
        documento = self.__cliente[self.__nombreBase][self.__nombreColeccionNotificaciones].find_one({})
        if documento is None:
            raise LookupError(f"No existe un documento en la colección '{self.__nombreColeccionNotificaciones}'.")
        modo = documento.get("modo")
        if modo is None:
            raise ValueError(f"El documento en '{self.__nombreColeccionNotificaciones}' debe contener el campo 'modo'.")
        return modo

    # Consulta el primer registro del documento de notificaciones_correo y devuelve incluirAdministradores.
    def incluirAdministradores(self) -> bool:
        documento = self.__cliente[self.__nombreBase][self.__nombreColeccionNotificaciones].find_one({})
        if documento is None:
            raise LookupError(f"No existe un documento en la colección '{self.__nombreColeccionNotificaciones}'.")
        incluirAdministradores = documento.get("incluirAdministradores")
        if incluirAdministradores is None:
            raise ValueError(f"El documento en '{self.__nombreColeccionNotificaciones}' debe contener el campo 'incluirAdministradores'.")
        return bool(incluirAdministradores)

    # Consulta el primer registro del documento de contacto_respaldo y devuelve el correo.
    def obtenerCorreoRespaldo(self) -> str:
        documento = self.__cliente[self.__nombreBase][self.__nombreColeccionContactoRespaldo].find_one({})
        if documento is None:
            raise LookupError(f"No existe un documento en la colección '{self.__nombreColeccionContactoRespaldo}'.")
        correo = documento.get("correo")
        if correo is None:
            raise ValueError(f"El documento en '{self.__nombreColeccionContactoRespaldo}' debe contener el campo 'correo'.")
        return correo

    # Cierra la conexión cuando el adaptador deja de utilizarse.
    def cerrar(self):
        if hasattr(self.__cliente, "close"):
            self.__cliente.close()

    def __crearCliente(self):
        if not self.__uri:
            raise ValueError("Falta configurar MONGODB_URI en el entorno.")
        return MongoClient(self.__uri)
