# from pathlib import Path
import subprocess
import os

from entidades.SystemInfo import SystemInfo, NivelError
from datetime import datetime

class MediaMTX:
    def iniciarMediaMTX(self):
        try:
            self.__sp = subprocess.Popen([os.getenv("MEDIAMTX_PATH")])
        except:
            raise SystemInfo("No se pudo iniciar el servicio de transmisión", NivelError.GRAVE, datetime.now())

    def detener(self):
        self.__sp.kill()

    @property
    def estaEnEjecucion(self) -> bool:
        return self.__sp.poll() is None