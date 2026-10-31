from src.Dominio.Filtros.filtro import Filtro


class ObtenerAudio(Filtro):
    """Filtro que expone la pista de audio del streaming de un box.

    SCRUM-571: recibe la salida de ``ConexionStreaming`` (el transporte
    activo ``ITransporteAudiovisual``) y separa la pista de audio de la de
    video, guardando en ``data`` una referencia al flujo de audio para que
    la consuma ``TranscribirAudio``.

    La separacion video/audio ya la realiza el transporte (ffmpeg descarta
    el video con ``-map 0:a:0 -vn`` y solo entrega ``TramaAudiovisual`` con
    PCM s16le): este filtro no re-decodifica ni fragmenta, solo expone el
    generador vivo ``transporte.tramas()`` manteniendo la naturaleza de
    streaming continuo.
    """

    def __init__(self):
        self.__data = None

    @property
    def data(self):
        """Streaming de audio vivo (generador de tramas) o None."""
        return self.__data

    @data.setter
    def data(self, valor):
        self.__data = valor

    def process(self, data):
        """Separa el audio y guarda su streaming en ``data``.

        ``data`` (parametro) es el mismo tipo que guarda
        ``ConexionStreaming.data``: el transporte activo con ``.tramas()``.
        Devuelve el iterador vivo de tramas de audio o ``None`` si no hay
        conexion. No materializa la secuencia: la referencia sigue siendo
        una fuente de lectura constante en memoria.
        """
        if data is None:
            return None

        # SCRUM-600: separar la pista de audio de la de video.
        # El transporte solo entrega audio (el video se descarto en ffmpeg),
        # asi que basta con exponer su generador de tramas sin copiarlo.
        tramas = data.tramas() if hasattr(data, "tramas") else data
        if tramas is None:
            return None

        # SCRUM-601: guardar la referencia al streaming de audio en data.
        self.__data = tramas
        return self.__data
