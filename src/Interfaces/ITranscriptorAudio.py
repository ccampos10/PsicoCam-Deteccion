from abc import ABC, abstractmethod
from src.entidades.AudioPreparado import AudioPreparado
from src.entidades.SegmentoTranscripcion import SegmentoTranscripcion


class ITranscriptorAudio(ABC):
    """Puerto para el motor local de transcripcion automatica de voz (ASR)."""

    @abstractmethod
    def transcribir(self, audio: AudioPreparado) -> list[SegmentoTranscripcion]:
        """Transcribe un bloque de audio preparado y devuelve la lista de segmentos
        con su texto y marca horaria.
        """
        pass