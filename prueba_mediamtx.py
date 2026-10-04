"""Prueba end-to-end del adaptador de MediaMTX (SCRUM-427/506/507/508).

Levanta un emulador de MediaMTX con ffmpeg en modo listener SRT, conecta el
adaptador real del proyecto y verifica:
  1. SCRUM-506 URL y parametros de red correctos.
  2. SCRUM-507 recepcion continua de audio y video.
  3. SCRUM-508 reconexion automatica tras la caida del servidor y su regreso.
"""
import array
import os
import socket
import subprocess
import sys
import threading
import time

RAIZ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(RAIZ, "src"))

from Interfaces.IConsumidorAudiovisual import IConsumidorAudiovisual
from Adaptadores.MediaMTXAdaptador import MediaMTXAdaptador
from entidades.ConfiguracionBoxMediaMTX import ConfiguracionBoxMediaMTX
from entidades.EstadoConexionMediaMTX import EstadoConexion
from entidades.OpcionesMediaMTX import OpcionesMediaMTX

PUERTO_SRT = 8890
CANAL = "box1"
fallos = []


def comprobar(condicion, descripcion):
    marca = "OK  " if condicion else "FALLA"
    print(f"  [{marca}] {descripcion}")
    if not condicion:
        fallos.append(descripcion)


CONFIG_YAML = """logLevel: info
logDestinations: [stdout]
rtsp: yes
rtspAddress: :%(puertoRtsp)d
rtspTransports: [tcp]
rtmp: no
hls: no
webrtc: no
srt: yes
srtAddress: :%(puerto)d
metrics: no
pprof: no
api: no
playback: no
moq: no
paths:
  all_others:
"""


class ServidorMediaMTX:
    """Servidor MediaMTX real (mediamtx-bin). Acepta publicacion y lectura por SRT."""

    def __init__(self, puerto=PUERTO_SRT, puertoRtsp=8554):
        self.puerto = puerto
        self.puertoRtsp = puertoRtsp
        self.proceso = None
        self.rutaConfig = f"/tmp/mediamtx_prueba_{puerto}.yml"
        self.rutaLog = f"/tmp/mediamtx_prueba_{puerto}.log"

    def iniciar(self):
        with open(self.rutaConfig, "w", encoding="utf-8") as archivo:
            archivo.write(CONFIG_YAML % {"puerto": self.puerto, "puertoRtsp": self.puertoRtsp})
        self.log = open(self.rutaLog, "wb")
        self.proceso = subprocess.Popen(["mediamtx", self.rutaConfig],
                                        stdin=subprocess.DEVNULL, stdout=self.log,
                                        stderr=subprocess.STDOUT, start_new_session=True)
        limite = time.time() + 15
        while time.time() < limite:
            if self.proceso.poll() is not None:
                print(f"  [AVISO] mediamtx termino (codigo {self.proceso.returncode})")
                return False
            if self.puertoSrtAbierto() and self.puertoRtspAbierto():
                return True
            time.sleep(0.3)
        return False

    def puertoSrtAbierto(self):
        """MediaMTX puede enlazar en IPv6, asi que se revisan udp y udp6."""
        for tabla in ("/proc/net/udp", "/proc/net/udp6"):
            try:
                with open(tabla, encoding="utf-8") as archivo:
                    for linea in archivo.readlines()[1:]:
                        campos = linea.split()
                        if int(campos[1].split(":")[1], 16) == self.puerto:
                            return True
            except FileNotFoundError:
                continue
        return False

    def puertoRtspAbierto(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(1.0)
            return s.connect_ex(("127.0.0.1", self.puertoRtsp)) == 0

    def detener(self):
        if self.proceso is None:
            return
        self.proceso.kill()
        try:
            self.proceso.wait(timeout=8)
        except Exception:
            pass
        self.proceso = None
        self.log.close()


class PublicadorSRT:
    """Simula la camara del box: publica en MediaMTX por SRT como caller."""

    def __init__(self, servidor, canal=CANAL):
        self.servidor = servidor
        self.canal = canal
        self.proceso = None

    def comando(self):
        return ["ffmpeg", "-hide_banner", "-loglevel", "warning", "-re",
                "-f", "lavfi", "-i", "testsrc=size=640x480:rate=15",
                "-re", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
                "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency",
                "-g", "15", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000",
                "-ac", "1", "-f", "mpegts",
                f"srt://127.0.0.1:{self.servidor.puerto}"
                f"?streamid=publish:{self.canal}&mode=caller&latency=250000"]

    def iniciar(self):
        self.log = open(f"/tmp/publicador_{self.canal}.log", "ab")
        self.proceso = subprocess.Popen(self.comando(), stdin=subprocess.DEVNULL,
                                        stdout=subprocess.DEVNULL, stderr=self.log)
        return self.esperarStream(20)

    def streamVisible(self):
        """MediaMTX ya expone el path y el lector SRT puede atenderlo."""
        resultado = subprocess.run(
            ["ffprobe", "-v", "error", "-rtsp_transport", "tcp", "-show_entries",
             "stream=codec_type", "-of", "csv=p=0",
             f"rtsp://127.0.0.1:{self.servidor.puertoRtsp}/{self.canal}"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10)
        return b"video" in resultado.stdout

    def esperarStream(self, segundos):
        limite = time.time() + segundos
        while time.time() < limite:
            if self.proceso.poll() is not None:
                return False
            if self.streamVisible():
                return True
            time.sleep(0.5)
        return False

    def detener(self):
        if self.proceso is None:
            return
        self.proceso.kill()
        try:
            self.proceso.wait(timeout=5)
        except Exception:
            pass
        self.proceso = None
        self.log.close()


class BitacoraMemoria:
    def __init__(self):
        self.registros = []

    def registrar(self, error):
        self.registros.append(error)


class Consumidor(IConsumidorAudiovisual):
    def __init__(self):
        self.fotogramas = 0
        self.bloques = 0
        self.muestras = 0
        self.energia = 0
        self.formas = set()
        self.bloqueo = threading.Lock()

    def recibir(self, trama):
        with self.bloqueo:
            if trama.hayVideo:
                self.fotogramas += 1
                self.formas.add((trama.imagen.shape, str(trama.imagen.dtype)))
            if trama.hayAudio:
                self.bloques += 1
                self.muestras += trama.numeroMuestras
                muestras = array.array("h")
                muestras.frombytes(trama.audio)
                self.energia += sum(m * m for m in muestras)


def main():
    print("=== Servidor MediaMTX real (mediamtx-bin) ===")
    servidor = ServidorMediaMTX()
    if not servidor.iniciar():
        print("No se pudo levantar el servidor MediaMTX")
        return 1
    print(f"  mediamtx escuchando SRT en :{PUERTO_SRT} y RTSP en :{servidor.puertoRtsp}")
    publicador = PublicadorSRT(servidor)
    if not publicador.iniciar():
        print("No se pudo publicar el stream de prueba en MediaMTX")
        servidor.detener()
        return 1
    print(f"  camara publicando en srt://127.0.0.1:{PUERTO_SRT}?streamid=publish:{CANAL}")

    bitacora = BitacoraMemoria()
    consumidor = Consumidor()


    # SCRUM-506: parametros de red explicitos (IP, puerto, canal, protocolo)
    configuracion = ConfiguracionBoxMediaMTX(
        nBox=1, host="127.0.0.1", puerto=PUERTO_SRT, canal=CANAL,
        protocolo="srt", latenciaMs=250)

    opciones = OpcionesMediaMTX(ancho=320, alto=240, fps=10, muestreoAudio=16000,
                                milisegundosAudio=100, delayInicialReconexion=1.0,
                                factorReconexion=1.6, delayMaximoReconexion=4.0,
                                jitter=0.0, timeoutSinDatos=5.0, timeoutEstablecimiento=6.0,
                                intentosAntesDeAlternativa=99)
    adaptador = MediaMTXAdaptador({1: configuracion}, registroBitacora=bitacora,
                                  opciones=opciones, consumidores=[consumidor])

    print("\n=== SCRUM-506: parametros de red ===")
    comprobar(configuracion.url ==
              f"srt://127.0.0.1:{PUERTO_SRT}?streamid=read:{CANAL}&mode=caller&latency=250000",
              f"URL de lectura SRT de MediaMTX correcta: {configuracion.url}")
    comprobar(adaptador.iniciar(1), "adaptador iniciado")

    print("\n=== SCRUM-507: recepcion continua de audio y video ===")
    time.sleep(8)
    estado = adaptador.estado(1)
    comprobar(estado.estado == EstadoConexion.CONECTADO, f"estado CONECTADO ({estado.estado.value})")
    comprobar(consumidor.fotogramas > 30,
              f"fotogramas de video recibidos: {consumidor.fotogramas}")
    comprobar(consumidor.bloques > 30, f"bloques de audio recibidos: {consumidor.bloques}")
    comprobar(consumidor.muestras > consumidor.bloques * 1000,
              f"muestras de audio: {consumidor.muestras}")
    rms = (consumidor.energia / consumidor.muestras) ** 0.5 if consumidor.muestras else 0
    comprobar(1000 < rms < 20000, f"señal de audio util, no silencio (rms={rms:.0f})")
    comprobar(all(f == ((240, 320, 3), 'uint8') for f in consumidor.formas),
              f"fotogramas BGR uint8 de 320x240: {consumidor.formas}")
    frame = adaptador.obtenerFrame(1)
    comprobar(frame is not None and frame.shape == (240, 320, 3),
              "obtenerFrame entrega el ultimo fotograma")
    comprobar(adaptador.estado(1).tramasAudio == consumidor.bloques,
              "el adaptador contabiliza las tramas entregadas")

    print("\n=== SCRUM-508: caida de red y reconexion automatica ===")
    fotogramasAntes = consumidor.fotogramas
    caidasAntes = estado.caidas
    publicador.detener()
    print("  la camara dejo de publicar (caida de red)")
    time.sleep(10)
    comprobar(estado.caidas > caidasAntes,
              f"la caida quedo registrada (caidas={estado.caidas}, mensaje='{estado.mensaje}')")
    with consumidor.bloqueo:
        fotogramasAlCaer = consumidor.fotogramas
    time.sleep(3)
    with consumidor.bloqueo:
        comproacion = consumidor.fotogramas
    comprobar(comproacion <= fotogramasAlCaer + 2,
              f"el box quedo sin senal (fotogramas {fotogramasAlCaer} -> {comproacion})")
    sinVideo = adaptador.estado(1).segundosSinVideo or 0.0
    comprobar(sinVideo > 3,
              f"llego a detectar la ausencia de video ({sinVideo:.1f}s)")
    avisos = [r.descripcion for r in bitacora.registros if r.nivel.name == "ADVERTENCIA"]
    comprobar(any("perdio la senal" in d for d in avisos),
              "la perdida de senal se registro en bitacora")

    print("  la camara vuelve a publicar")
    publicador.iniciar()
    limite = time.time() + 90
    while time.time() < limite:
        with consumidor.bloqueo:
            nuevo = consumidor.fotogramas
        if nuevo > fotogramasAntes + 20:
            break
        time.sleep(1)
    comprobar(consumidor.fotogramas > fotogramasAntes + 20,
              f"la senal se restablecio sola (fotogramas {fotogramasAntes} -> {consumidor.fotogramas})")
    comprobar(estado.reconexiones >= 1, f"reconexiones registradas: {estado.reconexiones}")
    comprobar(estado.estado == EstadoConexion.CONECTADO, f"estado final CONECTADO ({estado.estado.value})")

    print("\n=== Estado final ===")
    print(f"  {estado.toJSON}")
    for registro in bitacora.registros:
        print(f"  [bitacora] {registro.nivel.value}: {registro.descripcion}")

    adaptador.detenerTodos()
    publicador.detener()
    servidor.detener()
    time.sleep(0.5)
    comprobar(adaptador.estado(1).estado == EstadoConexion.DETENIDO, "el box quedo detenido")
    comprobar(servidor.proceso is None, "servidor MediaMTX detenido")

    print(f"\n=== RESULTADO: {'TODO OK' if not fallos else str(len(fallos)) + ' FALLAS'} ===")
    for fallo in fallos:
        print(f"  - {fallo}")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())