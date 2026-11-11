#!/usr/bin/env python
"""Prueba manual SCRUM-790: diarizacion + transcripcion en la terminal.

Corre los mismos filtros del pipeline (Diarizacion -> TranscribirAudio ->
Sincronizacion) sobre el AUDIO INTERNO del PC (fuente monitor de PipeWire,
sin usar el microfono) o sobre un archivo de audio, e imprime cada frase
con su hablante: "Persona1: ...", "Persona2: ...".

Para ver Persona1 Y Persona2 se necesitan dos voces distintas (reproduci
un video o audio de una conversacion con dos hablantes).

Uso desde la raiz del repo (con el entorno del proyecto):
  ./entorno/bin/python tests/prueba_diarizacion_transcripcion.py
  ./entorno/bin/python tests/prueba_diarizacion_transcripcion.py --archivo ruta/al/audio.wav
  ./entorno/bin/python tests/prueba_diarizacion_transcripcion.py --listar

No requiere MediaMTX, OBS, MongoDB ni Ollama.
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "src"))

import numpy as np

from Dominio.Filtros.diarizacion import Diarizacion
from Dominio.Filtros.sincronizacion import Sincronizacion
from Dominio.Filtros.TranscribirAudio import TranscribirAudio
from entidades.AudioPreparado import AudioPreparado

MUESTREO = 16000
SEGUNDOS_VENTANA = 5.0


def formatearSegundos(segundos: float) -> str:
    minutos, seg = divmod(int(segundos), 60)
    return f"{minutos:02d}:{seg:02d}"


def procesarVentana(ventana: AudioPreparado, diarizacion, transcripcion, sincronizacion, base):
    """Corre diarizacion + transcripcion sobre una ventana y muestra los turnos."""
    if ventana is None or ventana.esSilencio:
        return
    diarizacion.process(ventana)
    transcripcion.process(ventana)
    turnos = sincronizacion.process(transcripcion.data, diarizacion.data)
    if not turnos:
        return
    marca = formatearSegundos(ventana.tiempoInicio - base)
    for turno in turnos:
        hablante, frase = next(iter(turno.items()))
        print(f"[{marca}] {hablante}: {frase}", flush=True)


def fuentePorDefecto():
    """Devuelve la fuente monitor del sink por defecto (el audio interno)."""
    sink = subprocess.run(["pactl", "get-default-sink"], capture_output=True,
                          text=True, check=True).stdout.strip()
    return f"{sink}.monitor"


def listarFuentes():
    """Muestra las fuentes de captura de PipeWire disponibles y termina."""
    print("Fuentes de captura disponibles (pactl list sources short):")
    salida = subprocess.run(["pactl", "list", "sources", "short"],
                            capture_output=True, text=True, check=True).stdout
    for linea in salida.strip().splitlines():
        partes = linea.split("\t")
        print(f"  {partes[0]} | {partes[1]}")
    print("\nUso: tests/prueba_diarizacion_transcripcion.py --fuente <nombre>")
    print("El audio interno del PC es la fuente '<sink>.monitor' (por defecto).")


def modoCaptura(diarizacion, transcripcion, sincronizacion, fuente):
    """Captura una fuente de PipeWire (por defecto el audio interno del PC)
    con pw-record y procesa el audio en ventanas de SEGUNDOS_VENTANA."""
    comando = [
        "pw-record", "--raw",
        "--rate", str(MUESTREO),
        "--channels", "1",
        "--format", "s16",
        "--target", fuente,
        "-",
    ]
    print(f"Capturando '{fuente}' ({MUESTREO} Hz). Reproduci una conversacion... (Ctrl+C para terminar)\n")
    base = time.monotonic()
    proceso = subprocess.Popen(comando, stdout=subprocess.PIPE)
    acumulado = []
    try:
        while True:
            # Bloques de 0.1 s (1600 muestras x 2 bytes, s16le mono)
            bytesBloque = int(0.1 * MUESTREO) * 2
            datos = proceso.stdout.read(bytesBloque)
            if not datos:
                print("\nLa captura termino.")
                break
            acumulado.append(np.frombuffer(datos, dtype=np.int16).astype(np.float32) / 32768.0)
            muestras = sum(len(a) for a in acumulado)
            if muestras < int(SEGUNDOS_VENTANA * MUESTREO):
                continue
            pcm = np.concatenate(acumulado)
            acumulado = []
            inicio = time.monotonic() - SEGUNDOS_VENTANA
            ventana = AudioPreparado(
                nBox=0, audio=pcm, muestreo=MUESTREO,
                tiempoInicio=inicio, tiempoFin=inicio + SEGUNDOS_VENTANA,
            )
            procesarVentana(ventana, diarizacion, transcripcion, sincronizacion, base)
    except KeyboardInterrupt:
        print("\nTerminado por el usuario.")
    finally:
        proceso.terminate()


def modoArchivo(ruta: str, diarizacion, transcripcion, sincronizacion):
    """Procesa un archivo de audio completo en ventanas de SEGUNDOS_VENTANA."""
    import librosa

    audio, _ = librosa.load(ruta, sr=MUESTREO, mono=True)
    duracion = len(audio) / MUESTREO
    print(f"Procesando '{ruta}' ({duracion:.1f}s) en ventanas de {SEGUNDOS_VENTANA:.0f}s\n")
    base = 0.0
    paso = int(SEGUNDOS_VENTANA * MUESTREO)
    for i in range(0, len(audio), paso):
        trozo = audio[i:i + paso]
        if len(trozo) < MUESTREO // 2:   # ignora colas de menos de 0.5s
            break
        ventana = AudioPreparado(
            nBox=0, audio=trozo, muestreo=MUESTREO,
            tiempoInicio=i / MUESTREO, tiempoFin=(i + len(trozo)) / MUESTREO,
        )
        procesarVentana(ventana, diarizacion, transcripcion, sincronizacion, base)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archivo", default=None,
                        help="ruta a un audio (wav/mp3/etc). Si se omite captura el audio interno.")
    parser.add_argument("--listar", action="store_true",
                        help="muestra las fuentes de captura de PipeWire y termina.")
    parser.add_argument("--fuente", default=None,
                        help="fuente de PipeWire a capturar. Por defecto usa el monitor "
                             "del sink por defecto (el audio interno del PC).")
    args = parser.parse_args()

    if args.listar:
        listarFuentes()
        return

    from Adaptadores.FasterWhisperAdaptador import FasterWhisperAdaptador

    diarizacion = Diarizacion()
    transcripcion = TranscribirAudio(
        nombreModelo="base", creadorTranscriptor=FasterWhisperAdaptador)
    sincronizacion = Sincronizacion()

    if args.archivo:
        modoArchivo(args.archivo, diarizacion, transcripcion, sincronizacion)
    else:
        modoCaptura(diarizacion, transcripcion, sincronizacion,
                    fuente=args.fuente or fuentePorDefecto())


if __name__ == "__main__":
    main()
