import os
from datetime import datetime

from bson import ObjectId
from pymongo import MongoClient

from src.Interfaces.IRegistroBitacora import IRegistroBitacora


class BitacoraMongo(IRegistroBitacora):
    def __init__(self, cliente=None, uri=None, nombreBase=None, nombreColeccion=None):
        self.__uri = uri or os.getenv("MONGODB_URI")
        self.__nombreBase = nombreBase or os.getenv("MONGODB_DATABASE", "psicocam")
        self.__nombreColeccion = nombreColeccion or os.getenv(
            "MONGODB_BITACORA_COLLECTION", "bitacora"
        )
        self.__cliente = cliente or self.__crearCliente()
        self.__coleccion = self.__cliente[self.__nombreBase][self.__nombreColeccion]

    # Inserta un registro con el formato definido para la coleccion bitacora.
    def registrar(self, error, usuario="Sistema", accion="registrar_error", alerta=None):
        if error is None:
            raise ValueError("El registro de bitacora requiere un evento.")
        if not usuario:
            raise ValueError("El usuario de la bitacora no puede estar vacio.")
        if not accion:
            raise ValueError("La accion de la bitacora no puede estar vacia.")

        documento = {
            "fecha_hora": self.__convertirFecha(error.tiempo),
            "usuario": usuario,
            "clasificacion": self.__convertirClasificacion(error.nivel),
            "accion": accion,
            "detalle": error.descripcion,
            "alerta": self.__convertirAlerta(alerta),
        }
        resultado = self.__coleccion.insert_one(documento)
        return resultado.inserted_id

    # Cierra la conexion cuando el adaptador deja de utilizarse.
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
            return valor.isoformat()
        if isinstance(valor, str) and valor:
            return valor
        raise ValueError("El evento debe contener una fecha valida.")

    @staticmethod
    def __convertirClasificacion(valor):
        return getattr(valor, "value", valor)

    @staticmethod
    def __convertirAlerta(valor):
        if valor is None or isinstance(valor, ObjectId):
            return valor
        if isinstance(valor, str):
            try:
                return ObjectId(valor)
            except Exception as error:
                raise ValueError("La alerta debe ser un ObjectId valido.") from error
        raise ValueError("La alerta debe ser un ObjectId o una cadena valida.")
