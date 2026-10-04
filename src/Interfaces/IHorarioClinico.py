from abc import ABC, abstractmethod
from entidades.SesionClinica import SesionClinica

class IHorarioClinico(ABC):

    @abstractmethod
    def obtenerHorarioDiario(self) -> list[SesionClinica]:
        pass

    @abstractmethod
    def confirmarSesion(self, sesion: SesionClinica) -> bool:
        pass