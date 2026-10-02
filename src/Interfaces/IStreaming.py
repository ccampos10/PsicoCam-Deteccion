from abc import ABC, abstractmethod

class IStreaming(ABC):

    @abstractmethod
    def iniciar(self, nBox: int):
        """Inicia el streaming del numero de box indicado."""
        pass

    @abstractmethod
    def detener(self, nBox: int):
        """Detiene la transmicion en streaming del box indicado"""
        pass

    @abstractmethod
    def conectar(self, nBox: int):
        """Se conecta con la transmicion en streaming del box indicado"""
        pass