import os
import shutil

from Interfaces.ITransporteAudiovisual import ErrorTransporte
from entidades.ConfiguracionBoxMediaMTX import ProtocoloMediaMTX
from Adaptadores.Transporte.TransporteFFmpeg import TransporteFFmpeg
from Adaptadores.Transporte.TransporteOpenCV import TransporteOpenCV

try:
    import cv2
except Exception:  # pragma: no cover - opencv es dependencia opcional
    cv2 = None

TRANSPORTES = {
    TransporteFFmpeg.NOMBRE: (TransporteFFmpeg, (ProtocoloMediaMTX.SRT, ProtocoloMediaMTX.RTSP)),
    TransporteOpenCV.NOMBRE: (TransporteOpenCV, (ProtocoloMediaMTX.RTSP,)),
}

ORDEN_POR_DEFECTO = (TransporteFFmpeg.NOMBRE, TransporteOpenCV.NOMBRE)


class FabricaTransporte:
    """Selecciona el transporte de medios mas adecuado para la configuracion del box.

    ffmpeg es el preferido porque es el unico que decodifica audio y video por SRT.
    OpenCV queda como respaldo para boxes en RTSP cuando ffmpeg no esta disponible.
    """

    def __init__(self, preferencia: str = None):
        self.__preferencia = [p.strip().lower() for p in (preferencia or "").split(",") if p.strip()]

    def nombresDisponibles(self, ffmpegPath: str = None) -> list:
        disponibles = []
        if self.__hayFfmpeg(ffmpegPath):
            disponibles.append(TransporteFFmpeg.NOMBRE)
        if cv2 is not None:
            disponibles.append(TransporteOpenCV.NOMBRE)
        return disponibles

    def crear(self, config, opciones):
        """Devuelve un transporte para el box o lanza ``ErrorTransporte`` si no hay ninguno viable."""
        candidatos = self.candidatos(config, opciones)
        if not candidatos:
            raise ErrorTransporte(
                f"ningun transporte puede leer el box {config.nBox} por "
                f"{config.protocolo.upper()}. Instale ffmpeg con libSRT "
                "(recomendado, entrega audio y video) o configure el box con protocolo rtsp",
                config.url)
        return candidatos[0](config, opciones)

    def candidatos(self, config, opciones=None) -> list:
        """Lista de clases de transporte viables para la configuracion dada."""
        ffmpegPath = getattr(opciones, "ffmpegPath", None)
        viables = []
        for nombre in self.__orden():
            clase, protocolos = TRANSPORTES.get(nombre, (None, ()))
            if clase is None or config.protocolo not in protocolos:
                continue
            if clase is TransporteOpenCV and cv2 is None:
                continue
            if clase is TransporteFFmpeg and not self.__hayFfmpeg(ffmpegPath):
                continue
            viables.append(clase)
        return viables

    def __orden(self) -> list:
        preferido = [n for n in self.__preferencia if n in TRANSPORTES]
        return preferido + [n for n in ORDEN_POR_DEFECTO if n not in preferido]

    def __hayFfmpeg(self, ffmpegPath: str = None) -> bool:
        if ffmpegPath:
            return True
        if shutil.which("ffmpeg"):
            return True
        return any(os.path.isfile(os.path.join(os.getcwd(), nombre))
                   for nombre in ("ffmpeg", "ffmpeg.exe"))