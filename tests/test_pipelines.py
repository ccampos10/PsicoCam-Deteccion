"""SCRUM-697: prueba de flujo completa del pipeline (sin orquestador).

Instancia el Pipeline real y le entrega audio desde el microfono o desde un
archivo de audio/video. Muestra en la terminal, en tiempo real, la salida de
cada filtro y las alertas generadas. No usa MediaMTX/OBS, ni MongoDB, ni
envia correos: bitacora, alertas y notificador son sustitutos que imprimen.

Uso (desde la raiz del repo):
  python -m tests.test_pipelines --mic
  python -m tests.test_pipelines --archivo ruta/video.mp4
  python -m tests.test_pipelines --archivo ruta/video.mp4 --llm-test
  python -m tests.test_pipelines --mic --ventana 6 --min 4 --max 10
"""
import argparse
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from dotenv import load_dotenv

from src.entidades.TramaAudiovisual import TramaAudiovisual

MUESTREO = 16000
CANALES = 1
BLOQUE_SEGUNDOS = 0.1
BYTES_BLOQUE = int(MUESTREO * BLOQUE_SEGUNDOS) * 2 * CANALES

COLORES = {"etapa": "\033[1;36m", "alerta": "\033[1;31m", "ok": "\033[1;32m", "gris": "\033[90m", "fin": "\033[0m"}


def pintar(color: str, texto: str) -> str:
    return f"{COLORES[color]}{texto}{COLORES['fin']}"


# Fuentes de audio: generadores de TramaAudiovisual (PCM s16le, 16 kHz, mono)
def fuenteArchivo(ruta: str, nBox: int, detener: threading.Event, tiempoReal: bool = True):
    """Decodifica con ffmpeg (igual que TransporteFFmpeg) y entrega bloques de 100 ms."""
    ffmpeg = os.getenv("MEDIAMTX_FFMPEG_PATH") or shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("No se encontro ffmpeg: instalalo o define MEDIAMTX_FFMPEG_PATH.")
    comando = [ffmpeg, "-nostdin", "-hide_banner", "-nostats", "-loglevel", "error"]
    if tiempoReal:
        comando += ["-re"]  # lee a velocidad real para ver el flujo "en vivo"
    comando += ["-i", ruta, "-map", "0:a:0", "-vn", "-sn", "-dn",
                "-ac", str(CANALES), "-ar", str(MUESTREO), "-f", "s16le", "pipe:1"]
    proceso = subprocess.Popen(comando, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    indice = 0
    try:
        while not detener.is_set():
            trozo = proceso.stdout.read(BYTES_BLOQUE)
            if indice <= 5 or indice % 100 == 0:
                print(
                    f"[FUENTE-ARCHIVO] Trama={indice} "
                    f"bytes={len(trozo)} "
                    f"duracion={len(trozo) / (MUESTREO * CANALES * 2):.3f}s "
                    f"detener={detener.is_set()}"
                )
            if len(trozo) < BYTES_BLOQUE:
                break
            indice += 1
            yield TramaAudiovisual(nBox=nBox, audio=trozo, muestreo=MUESTREO,
                                   canales=CANALES, tiempo=time.monotonic(), indice=indice)
    finally:
        proceso.terminate()
        detener.set()


def fuenteMicrofono(nBox: int, detener: threading.Event, dispositivo=None):
    import sounddevice as sd

    cola: queue.Queue = queue.Queue(maxsize=800)

    def callback(datos, frames, tiempo, estado):
        try:
            cola.put_nowait(bytes(datos))
        except queue.Full:
            pass

    indice = 0
    with sd.RawInputStream(samplerate=MUESTREO, channels=CANALES, dtype="int16",
                           blocksize=int(MUESTREO * BLOQUE_SEGUNDOS),
                           device=dispositivo, callback=callback):
        print(pintar("ok", "Microfono abierto. Habla; Ctrl+C para terminar."))
        while not detener.is_set():
            try:
                trozo = cola.get(timeout=0.5)
            except queue.Empty:
                continue
            indice += 1
            yield TramaAudiovisual(nBox=nBox, audio=trozo, muestreo=MUESTREO,
                                   canales=CANALES, tiempo=time.monotonic(), indice=indice)


# Sustitutos de infraestructura (sin Mongo ni correo)
class BitacoraEnTerminal:
    def registrar(self, *args, **kwargs):
        detalle = kwargs.get("error") or (args[0] if args else "")
        print(pintar("gris", f"[BITACORA] {getattr(detalle, 'descripcion', detalle)}"))


class AlertasEnMemoria:
    def __init__(self):
        self.alertas = []

    def registrar(self, alerta):
        self.alertas.append(alerta)
        print(pintar("alerta", f"[ALERTAS] guardada en memoria: {alerta.toJSON}"))
        return f"mem-{len(self.alertas)}"


class NotificadorEnTerminal:
    def __init__(self):
        self.enviadas = 0

    def send(self, alerta):
        self.enviadas += 1
        print(pintar("alerta", f"[NOTIFICACION] (simulada) {alerta.toMensaje} -> {alerta.supervisor}"))
        return True


# Observador: imprime la salida de cada filtro a medida que fluye
class Observador:
    def __init__(self):
        self.inicio = time.monotonic()
        self.conteo = {}

    def __call__(self, etapa: str, dato):
        self.conteo[etapa] = self.conteo.get(etapa, 0) + 1
        t = time.monotonic() - self.inicio
        print(pintar("etapa", f"[{t:7.1f}s] {etapa}") + " " + self.__resumen(etapa, dato))

    @staticmethod
    def __resumen(etapa, dato) -> str:
        if dato is None:
            return "-> None"
        if etapa == "PrepararAudio":
            return (f"-> {dato.duracionAudio:.1f}s, rms={dato.energiaRms:.4f}, "
                    f"voz={dato.tieneVozActiva}, tramas={dato.cantidadTramas}")
        if etapa == "TranscribirAudio":
            return "-> " + (" | ".join(s.texto for s in dato) or "(sin texto)")
        if etapa == "ParametrosAcusticos":
            return "-> " + ", ".join(f"{k}={v:.2f}" if isinstance(v, float) else f"{k}={v}" for k, v in dato.items())
        if etapa == "ContextoLlama":
            positivos = [k for k, v in dato.items() if v is True and k != "analisisDisponible"]
            return f"-> indicadores en true: {positivos or 'ninguno'}"
        if etapa == "Combinacion":
            return f"-> parametros={'ok' if dato.get('parametros') else None}, llm={len(dato['clasificacionLLM'])} campos"
        if etapa in ("Clasificacion", "FiltroNotificacion"):
            return "-> " + (dato.toMensaje if hasattr(dato, "toMensaje") else str(dato))
        return f"-> {dato}"


def main():
    load_dotenv()
    p = argparse.ArgumentParser(description="Prueba de flujo completa del pipeline (SCRUM-697)")
    origen = p.add_mutually_exclusive_group(required=True)
    origen.add_argument("--mic", action="store_true", help="captar desde el microfono")
    origen.add_argument("--archivo", help="archivo de audio o video")
    p.add_argument("--box", type=int, default=1)
    p.add_argument("--supervisor", default="supervisor@prueba.cl")
    p.add_argument("--llm-test", action="store_true",
                   help="usa la respuesta simulada del LLM (MODELOLLM_TEST) en vez de Ollama")
    p.add_argument("--rapido", action="store_true", help="con --archivo, no limitar a tiempo real")
    p.add_argument("--ventana", type=float, default=6.0, help="ventana objetivo en segundos")
    p.add_argument("--min", type=float, default=4.0)
    p.add_argument("--max", type=float, default=10.0)
    args = p.parse_args()

    # Ventanas cortas para ver resultados pronto (el .env de produccion usa ~25 s).
    os.environ["VERBOSE"] = "True"
    os.environ["AUDIO_VENTANA_SEGUNDOS"] = str(args.ventana)
    os.environ["AUDIO_VENTANA_MIN_SEGUNDOS"] = str(args.min)
    os.environ["AUDIO_VENTANA_MAX_SEGUNDOS"] = str(args.max)
    os.environ["MODELOLLM_TEST"] = "true" if args.llm_test else "false"

    # Importar despues de fijar el entorno.
    from src.Dominio.pipeline import Pipeline

    detener = threading.Event()
    fuente = (fuenteMicrofono(args.box, detener) if args.mic
              else fuenteArchivo(args.archivo, args.box, detener, tiempoReal=not args.rapido))
    alertas, notificador = AlertasEnMemoria(), NotificadorEnTerminal()
    observador = Observador()

    pipeline = Pipeline(nBox=args.box, supervisor=args.supervisor, stop_event=detener,
                        fuente=fuente, bitacora=BitacoraEnTerminal(), alertas=alertas,
                        notificador=notificador, observador=observador)
    print(pintar("ok", f"Pipeline box {args.box} iniciado ({'microfono' if args.mic else args.archivo})"))
    try:
        pipeline.start()
    except KeyboardInterrupt:
        detener.set()
    finally:
        pipeline.stop()

    print(pintar("ok", "\n=== Resumen ==="))
    for etapa, n in observador.conteo.items():
        print(f"  {etapa}: {n} ejecucion(es)")
    print(f"  Alertas generadas: {len(alertas.alertas)}  |  notificaciones simuladas: {notificador.enviadas}")


if __name__ == "__main__":
    main()