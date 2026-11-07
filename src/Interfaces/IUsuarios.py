from abc import ABC, abstractmethod

class IUsuarios(ABC):
    @abstractmethod
    def obtenerCorreo(nombre: str) -> str:
        pass