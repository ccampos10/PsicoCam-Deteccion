from src.Dominio.Filtros.filtro import Filtro
from src.Interfaces.ITranscriptorAudio import ITranscriptorAudio
from src.Interfaces.IRegistroBitacora import IRegistroBitacora
from src.entidades.SegmentoTranscripcion import SegmentoTranscripcion


def crearTranscriptorWhisper(nombreModelo: str = "large",
                             idioma: str = "es",
                             dispositivo: str = None,
                             registroBitacora: IRegistroBitacora = None,
                             creador=None) -> ITranscriptorAudio:
    if creador is not None:
        return creador(nombreModelo=nombreModelo, idioma=idioma, dispositivo=dispositivo, registroBitacora=registroBitacora, precargar=True)
    from src.Adaptadores.WhisperAdaptador import WhisperAdaptador
    return WhisperAdaptador(
        nombreModelo=nombreModelo,
        idioma=idioma,
        dispositivo=dispositivo,
        registroBitacora=registroBitacora,
        precargar=True
    )


def crearTranscribirAudio(nombreModelo: str = "large",
                          idioma: str = "es",
                          dispositivo: str = None,
                          registroBitacora: IRegistroBitacora = None,
                          creadorTranscriptor=None):
    return TranscribirAudio(
        nombreModelo=nombreModelo,
        idioma=idioma,
        dispositivo=dispositivo,
        registroBitacora=registroBitacora,
        creadorTranscriptor=creadorTranscriptor,
    )


class TranscribirAudio(Filtro):
    def __init__(self, transcriptor: ITranscriptorAudio = None,
                 nombreModelo: str = "large",
                 idioma: str = "es",
                 dispositivo: str = None,
                 registroBitacora: IRegistroBitacora = None,
                 creadorTranscriptor=None):
        if transcriptor is None:
            transcriptor = crearTranscriptorWhisper(
                nombreModelo=nombreModelo,
                idioma=idioma,
                dispositivo=dispositivo,
                registroBitacora=registroBitacora,
                creador=creadorTranscriptor,
            )
        self.__transcriptor = transcriptor
        self.__data: list[SegmentoTranscripcion] = []

    @property
    def data(self) -> list[SegmentoTranscripcion]:
        return self.__data

    @data.setter
    def data(self, valor: list[SegmentoTranscripcion]):
        self.__data = valor

    def process(self, data) -> list[SegmentoTranscripcion]:
        if data is None:
            self.__data = []
            return self.__data

        segmentos = self.__transcriptor.transcribir(data)
        self.__data = segmentos if segmentos is not None else []
        return self.__data