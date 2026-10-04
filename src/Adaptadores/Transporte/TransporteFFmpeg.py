import os
import queue
import shutil
import subprocess
import threading
import time

try:
    import numpy as np
except Exception:  # pragma: no cover - numpy es dependencia obligatoria
    np = None

from Interfaces.ITransporteAudiovisual import ITransporteAudiovisual, ErrorTransporte
from entidades.ConfiguracionBoxMediaMTX import ProtocoloMediaMTX
from entidades.TramaAudiovisual import TramaAudiovisual

VARIANTE_COMPLETO = "completo"
VARIANTE_SOLO_VIDEO = "soloVideo"
VARIANTE_SOLO_AUDIO = "soloAudio"

PROTOCOLOS_FFMPEG = (ProtocoloMediaMTX.SRT, ProtocoloMediaMTX.RTSP)
opcionesTimeoutVerificacion = 10
SOPORTA_PROTOCOLOS = {}


class TransporteFFmpeg(ITransporteAudiovisual):
    """Transporte SRT/RTSP basado en el demonio ffmpeg.

    Es el unico camino que soporta SRT desde Python: las ruedas de PyAV y de
    OpenCV se distribuyen sin libSRT, mientras que ffmpeg permite leer el
    protocolo SRT con cifrado y baja latencia.

    ffmpeg se invoca una sola vez por box y desmultiplexa en dos tuberias del
    sistema: el video sale crudo BGR24 por stdout (fotogramas de tamano fijo) y
    el audio sale como PCM s16le por stderr. El log de ffmpeg se silencia para
    no contaminar el flujo de audio; el diagnostico de fallos se obtiene del
    codigo de salida, de la sonda TCP previa y del vigilante de datos.
    """

    NOMBRE = "ffmpeg"
    SIN_VIDEO = "el paquete numpy no esta instalado: no se puede decodificar video"
    SIN_FFMPEG = ("no se encontro el ejecutable de ffmpeg. Instale una build con libSRT "
                  "o defina MEDIAMTX_FFMPEG_PATH con la ruta completa del ejecutable")

    def __init__(self, config, opciones):
        self.__config = config
        self.__opciones = opciones
        self.__proceso = None
        self.__comando = None
        self.__cola = None
        self.__hilos = []
        self.__activo = False
        self.__variante = None
        self.__urlActiva = None
        self.__leyendoVideo = False
        self.__leyendoAudio = False
        self.__ultimoDato = 0.0
        self.__primerDato = threading.Event()
        self.__bloqueo = threading.Lock()
        self.__tramasVideo = 0
        self.__tramasAudio = 0
        self.__descartadas = 0
        self.__bytesAudio = 0
        self.__indice = 0

    @property
    def nombre(self) -> str:
        return self.NOMBRE

    @property
    def url(self) -> str:
        return self.__urlActiva or self.__config.url

    @property
    def leyendoVideo(self) -> bool:
        return self.__leyendoVideo

    @property
    def leyendoAudio(self) -> bool:
        return self.__leyendoAudio

    @property
    def variantes(self) -> tuple:
        return self.__variantes()

    def metricas(self) -> dict:
        with self.__bloqueo:
            return {
                "url": self.url,
                "variante": self.__variante,
                "tramasVideo": self.__tramasVideo,
                "tramasAudio": self.__tramasAudio,
                "bytesAudio": self.__bytesAudio,
                "descartadas": self.__descartadas,
                "leyendoVideo": self.__leyendoVideo,
                "leyendoAudio": self.__leyendoAudio,
            }

    def abrir(self):
        problemas = []
        for variante in self.__variantes():
            try:
                self.__arrancar(variante)
                return
            except ErrorTransporte as error:
                problemas.append(f"{variante}: {error.mensaje}")
                reintentable = error.reintentable
                self.__liberarRecursos()
                if not reintentable:
                    break
        raise ErrorTransporte(
            f"no se pudo establecer la suscripcion con ffmpeg ({'; '.join(problemas)})",
            self.__config.url)

    def tramas(self):
        intervalo = max(0.1, min(0.5, self.__opciones.timeoutSinDatos / 4.0))
        while True:
            if not self.estaActivo():
                return
            try:
                trama = self.__cola.get(timeout=intervalo)
            except queue.Empty:
                self.__controlarVivo()
                continue
            yield trama
            if not self.estaActivo():
                return

    def estaActivo(self) -> bool:
        if not self.__activo:
            return False
        return self.__proceso is None or self.__proceso.poll() is None

    def cerrar(self):
        self.__activo = False
        self.__liberarRecursos()

    # --- internas -----------------------------------------------------------

    def __variantes(self) -> tuple:
        """Escalona la forma de la salida hasta dar con las pistas disponibles."""
        if np is None:
            return (VARIANTE_SOLO_AUDIO,)
        return (VARIANTE_COMPLETO, VARIANTE_SOLO_VIDEO, VARIANTE_SOLO_AUDIO)

    def __arrancar(self, variante: str):
        ruta = self.__rutaFfmpeg()
        if not self.__soportaProtocolo(ruta):
            raise ErrorTransporte(
                f"el ffmpeg de '{ruta}' se compilo sin soporte {self.__config.protocolo.upper()}; "
                "instale una build con libSRT o use el protocolo rtsp", self.__config.url)
        comando = self.__construirComando(variante)
        url = comando[comando.index("-i") + 1]
        try:
            proceso = subprocess.Popen(
                comando,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
        except FileNotFoundError:
            raise ErrorTransporte(self.SIN_FFMPEG, self.__config.url)
        except Exception as error:
            raise ErrorTransporte(f"no se pudo ejecutar ffmpeg: {error}", self.__config.url)

        self.__proceso = proceso
        self.__comando = comando
        self.__variante = variante
        self.__urlActiva = url
        self.__activo = True
        self.__cola = queue.Queue(maxsize=self.__opciones.colaMaxima)
        self.__primerDato = threading.Event()
        self.__ultimoDato = time.monotonic()

        if variante != VARIANTE_SOLO_AUDIO:
            self.__hilos.append(self.__arrancarHilo(self.__leerVideo, "video"))
        if variante != VARIANTE_SOLO_VIDEO:
            self.__hilos.append(self.__arrancarHilo(self.__leerAudio, "audio"))

        inicio = time.monotonic()
        while True:
            if self.__primerDato.is_set():
                self.__leyendoVideo = variante != VARIANTE_SOLO_AUDIO
                self.__leyendoAudio = variante != VARIANTE_SOLO_VIDEO
                return
            codigo = self.__proceso.poll()
            if codigo is not None:
                raise ErrorTransporte(
                    f"ffmpeg finalizo de inmediato con codigo {codigo} al abrir {url}", url)
            if time.monotonic() - inicio >= self.__opciones.timeoutEstablecimiento:
                raise ErrorTransporte(
                    f"no llego señal de {url} en {self.__opciones.timeoutEstablecimiento:g}s",
                    url, reintentable=False)
            time.sleep(0.05)

    def __arrancarHilo(self, objetivo, nombre: str) -> threading.Thread:
        hilo = threading.Thread(target=objetivo, name=f"ffmpeg-{nombre}-{self.__config.nBox}", daemon=True)
        hilo.start()
        return hilo

    def __construirComando(self, variante: str) -> list:
        opciones = self.__opciones
        config = self.__config
        url = config.url

        comando = [self.__rutaFfmpeg(), "-nostdin", "-hide_banner", "-nostats",
                   "-loglevel", "quiet"]

        if variante != VARIANTE_SOLO_AUDIO:
            comando += ["-thread_queue_size", "512"]
        if config.protocolo == ProtocoloMediaMTX.RTSP:
            comando += ["-rtsp_transport", "tcp",
                        "-analyzeduration", "3000000",
                        "-probesize", "3000000"]
        elif config.protocolo == ProtocoloMediaMTX.SRT:
            comando += ["-connect_timeout", str(max(1, int(opciones.timeoutConexion * 1000)))]
        # La baja latencia se gobierna con el parámetro latency de SRT. No se usan
        # -flags low_delay ni -fflags nobuffer: descartan los paquetes de audio que
        # llegan con retraso y dejan la pista de audio incompleta.
        comando += ["-i", url]

        if variante != VARIANTE_SOLO_AUDIO:
            filtro = (f"scale={opciones.ancho}:{opciones.alto}:force_original_aspect_ratio=decrease,"
                      f"pad={opciones.ancho}:{opciones.alto}:(ow-iw)/2:(oh-ih)/2,"
                      f"fps={opciones.fps}")
            comando += ["-map", "0:v:0", "-an", "-sn", "-dn",
                        "-vf", filtro,
                        "-pix_fmt", "bgr24", "-f", "rawvideo", "pipe:1"]
        if variante != VARIANTE_SOLO_VIDEO:
            comando += ["-map", "0:a:0", "-vn", "-sn", "-dn",
                        "-ac", str(opciones.canalesAudio),
                        "-ar", str(opciones.muestreoAudio),
                        "-f", "s16le", "pipe:2"]
        return comando

    def __rutaFfmpeg(self) -> str:
        candidatos = []
        if self.__opciones.ffmpegPath:
            candidatos.append(self.__opciones.ffmpegPath)
        enElPath = shutil.which("ffmpeg")
        if enElPath:
            candidatos.append(enElPath)
        candidatos += [os.path.join(os.getcwd(), "ffmpeg.exe"),
                       os.path.join(os.getcwd(), "ffmpeg")]
        for candidato in candidatos:
            if candidato and os.path.isfile(candidato) and os.access(candidato, os.X_OK):
                return candidato
        if enElPath:
            return enElPath
        raise ErrorTransporte(self.SIN_FFMPEG, self.__config.url)

    def __soportaProtocolo(self, ruta: str) -> bool:
        """Verifica (una sola vez por ejecutable) que ffmpeg tenga el protocolo habilitado."""
        protocolo = self.__config.protocolo
        if protocolo not in PROTOCOLOS_FFMPEG:
            return True
        cache = SOPORTA_PROTOCOLOS.get(ruta)
        if cache is None:
            try:
                salida = subprocess.run([ruta, "-hide_banner", "-protocols"],
                                        capture_output=True, text=True,
                                        timeout=opcionesTimeoutVerificacion)
                cache = set(salida.stdout.split())
            except Exception:
                cache = True
            SOPORTA_PROTOCOLOS[ruta] = cache
        if cache is True:
            return True
        return protocolo in cache

    def __leerVideo(self):
        opciones = self.__opciones
        total = opciones.bytesPorFotograma
        pendiente = bytearray()
        salida = self.__proceso.stdout
        try:
            while self.__activo:
                trozo = salida.read(total - len(pendiente))
                if not trozo:
                    break
                pendiente.extend(trozo)
                if len(pendiente) == total:
                    imagen = np.frombuffer(bytes(pendiente), dtype=np.uint8)
                    pendiente.clear()
                    self.__publicar(TramaAudiovisual(
                        nBox=self.__config.nBox,
                        imagen=imagen.reshape(opciones.alto, opciones.ancho, 3).copy(),
                        indice=self.__siguienteIndice()))
        except Exception:
            pass
        finally:
            self.__marcarFin("video")

    def __leerAudio(self):
        opciones = self.__opciones
        bloque = opciones.bytesPorBloqueAudio
        salida = self.__proceso.stderr
        try:
            while self.__activo:
                trozo = salida.read(bloque)
                if not trozo:
                    break
                if len(trozo) < bloque:
                    # Bloque final incompleto: se descarta para no desalinear los siguientes.
                    break
                self.__publicar(TramaAudiovisual(
                    nBox=self.__config.nBox,
                    audio=trozo,
                    muestreo=opciones.muestreoAudio,
                    canales=opciones.canalesAudio,
                    indice=self.__siguienteIndice()))
        except Exception:
            pass
        finally:
            self.__marcarFin("audio")

    def __publicar(self, trama: TramaAudiovisual):
        self.__primerDato.set()
        self.__ultimoDato = time.monotonic()
        with self.__bloqueo:
            if trama.hayVideo:
                self.__tramasVideo += 1
            if trama.hayAudio:
                self.__tramasAudio += 1
                self.__bytesAudio += len(trama.audio)
        while True:
            try:
                self.__cola.put_nowait(trama)
                return
            except queue.Full:
                try:
                    self.__cola.get_nowait()
                except queue.Empty:
                    return
                with self.__bloqueo:
                    self.__descartadas += 1

    def __siguienteIndice(self) -> int:
        with self.__bloqueo:
            self.__indice += 1
            return self.__indice

    def __marcarFin(self, pista: str):
        if pista == "video":
            self.__leyendoVideo = False
        else:
            self.__leyendoAudio = False

    def __controlarVivo(self):
        proceso = self.__proceso
        if proceso is not None and proceso.poll() is not None:
            raise ErrorTransporte(
                f"ffmpeg termino de forma inesperada (codigo {proceso.returncode})", self.url)
        if not self.__leyendoVideo and not self.__leyendoAudio:
            raise ErrorTransporte("el flujo de MediaMTX se agoto", self.url)
        silencio = time.monotonic() - self.__ultimoDato
        if silencio >= self.__opciones.timeoutSinDatos:
            raise ErrorTransporte(
                f"no se recibieron datos durante {silencio:.1f}s", self.url)

    def __liberarRecursos(self):
        self.__activo = False
        proceso = self.__proceso
        self.__proceso = None
        if proceso is not None:
            if proceso.poll() is None:
                try:
                    proceso.terminate()
                except Exception:
                    pass
                try:
                    proceso.wait(timeout=2.0)
                except Exception:
                    try:
                        proceso.kill()
                    except Exception:
                        pass
                    try:
                        proceso.wait(timeout=2.0)
                    except Exception:
                        pass
            for tuberia in (proceso.stdout, proceso.stderr, proceso.stdin):
                try:
                    if tuberia is not None:
                        tuberia.close()
                except Exception:
                    pass
        for hilo in self.__hilos:
            try:
                hilo.join(timeout=1.0)
            except Exception:
                pass
        self.__hilos = []
        if self.__cola is not None:
            while True:
                try:
                    self.__cola.get_nowait()
                except queue.Empty:
                    break
        self.__leyendoVideo = False
        self.__leyendoAudio = False