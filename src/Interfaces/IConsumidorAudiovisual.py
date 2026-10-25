from abc import ABC, abstractmethod

from src.entidades.TramaAudiovisual import TramaAudiovisual


class IConsumidorAudiovisual(ABC):
    """Puerto de salida de la senal de audio en vivo.

    Es el punto de inyeccion hacia los modelos de transcripcion de voz (ASR) y
    de analisis acustico: basta con implementar ``recibir`` para consumir el
    audio de todos los boxes sin conocer los detalles de la red. El audio
    llega incrustado como pista dentro del video de la camara, pero el video
    se descarta antes y aqui solo se recibe audio.
    """

    @abstractmethod
    def recibir(self, trama: TramaAudiovisual):
        """Procesa un bloque de audio del box indicado en la trama."""
        pass