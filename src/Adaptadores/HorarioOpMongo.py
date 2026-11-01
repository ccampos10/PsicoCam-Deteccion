import os
from datetime import datetime

from pymongo import MongoClient

from src.Interfaces.IHorarioOperacion import IHorarioOperacion

# Consultar el horario de operación desde MongoDB.
class HorarioOpMongo(IHorarioOperacion):
    def __init__(self, cliente=None, uri=None, nombreBase=None, nombreColeccion=None):
        self.__uri = uri or os.getenv("MONGODB_URI")
        self.__nombreBase = nombreBase or os.getenv("MONGODB_DATABASE", "psicocam")
        self.__nombreColeccion = nombreColeccion or os.getenv("MONGODB_HORA_OPERACION_COLLECTION", "hora_operacion")
        self.__cliente = cliente or self.__crearCliente()

    # Consulta el documento único que contiene la hora de inicio y término.
    def obtenerHorario(self) -> tuple[datetime, datetime]:
        documento = self.__cliente[self.__nombreBase][self.__nombreColeccion].find_one({})
        if documento is None:
            raise LookupError(f"No existe un documento en la colección '{self.__nombreColeccion}'.")
        horaInicio = self.__convertirFecha(documento.get("horaInicio"))
        horaTermino = self.__convertirFecha(documento.get("horaTermino"))
        if horaInicio is None or horaTermino is None:
            raise ValueError("El documento hora_operacion debe contener horaInicio y horaTermino válidas.")
        return horaInicio, horaTermino

    # Cierra la conexión cuando el adaptador deja de utilizarse.
    def cerrar(self):
        if hasattr(self.__cliente, "close"):
            self.__cliente.close()

    def __crearCliente(self):
        if not self.__uri:
            raise ValueError("Falta configurar MONGODB_URI en el entorno.")
        return MongoClient(self.__uri)

    @staticmethod
    def __convertirFecha(valor):
        if isinstance(valor, datetime):
            return valor
        if isinstance(valor, str):
            try:
                return datetime.fromisoformat(valor.replace("Z", "+00:00"))
            except ValueError:
                return None
        return None
