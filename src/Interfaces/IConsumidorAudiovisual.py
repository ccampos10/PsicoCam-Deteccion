from abc import ABC, abstractmethod

from entidades.TramaAudiovisual import TramaAudiovisual


class IConsumidorAudiovisual(ABC):
    """Puerto de salida de la senal audiovisual viva.

    Es el punto de inyeccion hacia los modelos de transcripcion de voz (ASR) y
    de analisis acustico: basta con implementar ``recibir`` para consumir la
    senal de todos los boxes sin conocer los detalles de la red.
    """

    @abstractmethod
    def recibir(self, trama: TramaAudiovisual):
        """Procesa una trama de audio y/o video del box indicado en la trama."""
        pass