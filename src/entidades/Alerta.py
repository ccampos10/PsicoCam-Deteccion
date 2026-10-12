from datetime import datetime
from enum import Enum

class CategoriaAlerta(Enum):
    RS = "RS"
    VD = "VD"

class NivelAlerta(Enum):
    BAJO = "Bajo"
    MEDIO = "Medio"
    ALTO = "Alto"

class Alerta:
    def __init__(self, fecha: datetime, nBox: int, categoria: CategoriaAlerta, nivel: NivelAlerta, supervisor: str, fragmentoConversacion: str):
        self.__fecha = fecha
        self.__nBox = nBox
        self.__categoria = categoria
        self.__nivel = nivel
        self.__supervisor = supervisor
        self.__fragmentoConversacion = fragmentoConversacion

    @property
    def fecha(self):
        return self.__fecha

    @property
    def nBox(self):
        return self.__nBox

    @property
    def categoria(self) -> CategoriaAlerta:
        return self.__categoria

    @property
    def nivel(self) -> NivelAlerta:
        return self.__nivel

    @property
    def supervisor(self):
        return self.__supervisor

    @property
    def fragmentoConversacion(self):
        return self.__fragmentoConversacion

    @property
    def toJSON(self):
        return f"{{ fecha: {self.__fecha}, nBox: {self.__nBox}, categoria: {self.__categoria}, nivel: {self.__nivel}, supervisor: {self.__supervisor}, fragmentoConversacion: {self.__fragmentoConversacion} }}"

    @property
    def toMensaje(self):
        return f"Alerta generada: box-{self.__nBox}, {self.__categoria.value}, Nivel {self.__nivel.value}"