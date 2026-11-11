"""Prueba manual SCRUM-790: diarizacion + transcripcion en la terminal.

Corre los mismos filtros del pipeline (Diarizacion -> TranscribirAudio ->
Sincronizacion) sobre el microfono o un archivo de audio e imprime cada
frase con su hablante: "Persona1: ...", "Persona2: ...".

Para ver Persona1 Y Persona2 se necesitan dos voces distintas hablando
(dos personas frente al microfono, o un audio de conversacion real).

Uso desde la raiz del repo (con el entorno del proyecto):
  ./entorno/bin/python tests/prueba_diarizacion_transcripcion.py
  ./entorno/bin/python tests/prueba_diarizacion_transcripcion.py --archivo ruta/al/audio.wav

No requiere MediaMTX, OBS, MongoDB ni Ollama.
"""
import argparse
import queue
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


def modoMicrofono(diarizacion, transcripcion, sincronizacion):
    """Captura el microfono en ventanas de SEGUNDOS_VENTANA y las procesa."""
    import sounddevice as sd

    cola = queue.Queue()

    def callback(indata, frames, tiempo, estado):
        cola.put(indata.copy())

    base = time.monotonic()
    print(f"Escuchando el microfono ({MUESTREO} Hz). Hablen... (Ctrl+C para terminar)\n")
    acumulado = []
    try:
        with sd.InputStream(samplerate=MUESTREO, channels=1, dtype="int16",
                            blocksize=1600, callback=callback):
            while True:
                bloque = cola.get()                     # (N, 1) int16
                acumulado.append(bloque[:, 0])
                muestras = sum(len(a) for a in acumulado)
                if muestras < int(SEGUNDOS_VENTANA * MUESTREO):
                    continue
                pcm = (np.concatenate(acumulado).astype(np.float32) / 32768.0)
                acumulado = []
                inicio = time.monotonic() - SEGUNDOS_VENTANA
                ventana = AudioPreparado(
                    nBox=0, audio=pcm, muestreo=MUESTREO,
                    tiempoInicio=inicio, tiempoFin=inicio + SEGUNDOS_VENTANA,
                )
                procesarVentana(ventana, diarizacion, transcripcion, sincronizacion, base)
    except KeyboardInterrupt:
        print("\nTerminado por el usuario.")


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
                        help="ruta a un audio (wav/mp3/etc). Si se omite usa el microfono.")
    args = parser.parse_args()

    from Adaptadores.FasterWhisperAdaptador import FasterWhisperAdaptador

    diarizacion = Diarizacion()
    transcripcion = TranscribirAudio(
        nombreModelo="base", creadorTranscriptor=FasterWhisperAdaptador)
    sincronizacion = Sincronizacion()

    if args.archivo:
        modoArchivo(args.archivo, diarizacion, transcripcion, sincronizacion)
    else:
        modoMicrofono(diarizacion, transcripcion, sincronizacion)


if __name__ == "__main__":
    main()
