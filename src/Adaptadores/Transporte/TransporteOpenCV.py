import os
import time

try:
    import cv2
except Exception:  # pragma: no cover - opencv es dependencia opcional
    cv2 = None

from Interfaces.ITransporteAudiovisual import ITransporteAudiovisual, ErrorTransporte
from entidades.ConfiguracionBoxMediaMTX import ProtocoloMediaMTX
from entidades.TramaAudiovisual import TramaAudiovisual

SIN_OPENCV = ("no se encontro OpenCV (opencv-python). Instale el paquete para usar "
              "este transporte de respaldo, que ademas solo entrega video")


class TransporteOpenCV(ITransporteAudiovisual):
    """Transporte de respaldo basado en OpenCV.

    Solo entrega video y unicamente sobre protocolos que OpenCV soporta de forma
    nativa (RTSP, HTTP, archivo). Se usa cuando no hay ffmpeg disponible y el
    box fue configurado con un protocolo compatible, para no dejar el box sin
    senal mientras se resuelve la instalacion de ffmpeg.
    """

    NOMBRE = "opencv"
    FALLOS_CONSECUTIVOS_ADMISIBLES = 15
    INTERVALO_LECTURA = 0.005

    def __init__(self, config, opciones):
        self.__config = config
        self.__opciones = opciones
        self.__captura = None
        self.__activo = False
        self.__tramas = 0

    @property
    def nombre(self) -> str:
        return self.NOMBRE

    @property
    def url(self) -> str:
        return self.__config.url

    @property
    def leyendoVideo(self) -> bool:
        return self.__activo

    @property
    def leyendoAudio(self) -> bool:
        return False

    @property
    def protocolosSoportados(self) -> tuple:
        return (ProtocoloMediaMTX.RTSP,)

    def metricas(self) -> dict:
        return {"url": self.url, "tramasVideo": self.__tramas, "leyendoAudio": False}

    def abrir(self):
        if cv2 is None:
            raise ErrorTransporte(SIN_OPENCV, self.__config.url)
        if self.__config.protocolo not in self.protocolosSoportados:
            raise ErrorTransporte(
                f"OpenCV no soporta el protocolo {self.__config.protocolo.upper()}; "
                "solo se puede leer por RTSP", self.__config.url)
        os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
        try:
            captura = cv2.VideoCapture(self.__config.url, cv2.CAP_FFMPEG)
        except Exception as error:
            raise ErrorTransporte(f"no se pudo abrir la captura de video: {error}", self.__config.url)
        if captura is None or not captura.isOpened():
            if captura is not None:
                captura.release()
            raise ErrorTransporte(f"OpenCV no logro abrir {self.__config.url}", self.__config.url)
        self.__captura = captura
        self.__activo = True
        self.__tramas = 0

    def tramas(self):
        fallos = 0
        indice = 0
        while self.estaActivo():
            ok, imagen = self.__captura.read()
            if not ok or imagen is None:
                fallos += 1
                if fallos >= self.FALLOS_CONSECUTIVOS_ADMISIBLES:
                    raise ErrorTransporte("el flujo de video se interrumpio", self.url)
                time.sleep(self.INTERVALO_LECTURA)
                continue
            fallos = 0
            indice += 1
            yield TramaAudiovisual(nBox=self.__config.nBox, imagen=imagen, indice=indice)

    def estaActivo(self) -> bool:
        return self.__activo and self.__captura is not None

    def cerrar(self):
        self.__activo = False
        captura = self.__captura
        self.__captura = None
        if captura is not None:
            try:
                captura.release()
            except Exception:
                pass