from enum import Enum
from datetime import datetime

class NivelError(Enum):
    INFORMACION = "Información"
    ADVERTENCIA = "Advertencia"
    GRAVE = "Grave"

class SystemInfo(Exception):

    def __init__(self, descripcion: str, nivel: NivelError, tiempo: datetime):
        self.__descripcion = descripcion
        self.__nivel = nivel
        self.__tiempo = tiempo

    @property
    def descripcion(self) -> str:
        
        return self.__descripcion

    @property
    def nivel(self) -> NivelError:
        return self.__nivel

    @property
    def tiempo(self) -> datetime:
        return self.__tiempo

    @property
    def toJSON(self) -> str:
        return f"{{ descripcion: {self.__descripcion}, nivel: {self.__nivel}, tiempo: {self.__tiempo} }}"