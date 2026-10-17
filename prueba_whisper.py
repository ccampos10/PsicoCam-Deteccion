import argparse
import os
import queue
import sys
import time
from datetime import datetime

RUTA_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src")
if RUTA_SRC not in sys.path:
    sys.path.insert(0, RUTA_SRC)

from entidades.TramaAudiovisual import TramaAudiovisual
from Adaptadores.WhisperAdaptador import WhisperAdaptador
from Dominio.Filtros.ObtenerAudio import ObtenerAudio
from Dominio.Filtros.PrepararAudio import PrepararAudio
from Dominio.Filtros.TranscribirAudio import TranscribirAudio

class TransporteMicrofonoLocal:
    # Simula ITransporteAudiovisual capturando el microfono local en tiempo real.

    def __init__(self, nBox: int = 1, muestreo: int = 16000, canales: int = 1, msBloque: int = 100):
        self.__nBox = nBox
        self.__muestreo = muestreo
        self.__canales = canales
        self.__muestrasPorBloque = int(muestreo * (msBloque / 1000.0))
        self.__cola = queue.Queue(maxsize=250)
        self.__activo = False
        self.__indice = 0
        self.__stream = None

    def abrir(self):
        try:
            import sounddevice as sd
        except ImportError as error:
            raise RuntimeError(
                "Para capturar el microfono instala 'sounddevice': pip install sounddevice"
            ) from error

        def callback(indata, frames, time_info, status):
            if not self.__activo:
                return
            self.__indice += 1
            trama = TramaAudiovisual(
                nBox=self.__nBox,
                audio=bytes(indata),
                muestreo=self.__muestreo,
                canales=self.__canales,
                tiempo=time.monotonic(),
                indice=self.__indice,
            )
            try:
                self.__cola.put_nowait(trama)
            except queue.Full:
                try:
                    self.__cola.get_nowait()
                    self.__cola.put_nowait(trama)
                except queue.Empty:
                    pass

        self.__activo = True
        self.__stream = sd.RawInputStream(
            samplerate=self.__muestreo,
            blocksize=self.__muestrasPorBloque,
            channels=self.__canales,
            dtype="int16",
            callback=callback,
        )
        self.__stream.start()

    def tramas(self):
        while self.__activo:
            try:
                trama = self.__cola.get(timeout=0.5)
                yield trama
            except queue.Empty:
                continue

    def cerrar(self):
        self.__activo = False
        if self.__stream is not None:
            try:
                self.__stream.stop()
                self.__stream.close()
            except Exception:
                pass
            self.__stream = None


def main():
    parser = argparse.ArgumentParser(
        description="Prueba transcripcion"
    )
    parser.add_argument("--modelo", default="large", help="Modelo Whisper (por defecto: 'large')")
    parser.add_argument("--ventana", type=float, default=5.0, help="Segundos por ventana (por defecto: 5.0)")
    parser.add_argument("--idioma", default="es", help="Idioma (por defecto: 'es')")
    args = parser.parse_args()

    print("=" * 70)
    print(f"Iniciando prueba con Whisper ('{args.modelo}')")
    print("Cargando modelo...")
    print("=" * 70)

    # crear adaptador y cargar el modelo 
    adaptadorWhisper = WhisperAdaptador(
        nombreModelo=args.modelo,
        idioma=args.idioma,
        precargar=True,
    )

    # instanciar los filtros de la tuberia
    filtroObtenerAudio = ObtenerAudio()
    filtroPrepararAudio = PrepararAudio(duracionVentanaSegundos=args.ventana)
    filtroTranscribir = TranscribirAudio(transcriptor=adaptadorWhisper)

    # abrimos el microfono
    transporte = TransporteMicrofonoLocal(nBox=1)
    transporte.abrir()
    filtroObtenerAudio.process(transporte)

    print(f"\n[OK] Escuchando microfono en vivo (ventanas de {args.ventana}s).")
    print("Habla frente al microfono. Presiona Ctrl + C para detener.\n")

    bloque = 0
    try:
        while True:
            filtroPrepararAudio.process(filtroObtenerAudio.data)
            audioPreparado = filtroPrepararAudio.data

            if audioPreparado is None or not audioPreparado.hayAudio:
                continue

            bloque += 1
            inicioInferencia = time.perf_counter()

            filtroTranscribir.process(audioPreparado)
            segmentos = filtroTranscribir.data

            tiempoInferencia = time.perf_counter() - inicioInferencia
            horaActual = datetime.now().strftime("%H:%M:%S")

            print(
                f"--- Bloque #{bloque} ({horaActual}) | "
                f"Audio: {audioPreparado.duracionAudio:.1f}s | "
                f"Inferencia: {tiempoInferencia:.2f}s ---"
            )

            if not segmentos:
                print("  (Sin voz detectada en esta ventana)")
            else:
                for seg in segmentos:
                    print(f"  [{seg.marcaHorariaTexto}] | Texto: {seg.texto}")
            print()

    except KeyboardInterrupt:
        print("\nDeteniendo prueba...")
    finally:
        transporte.cerrar()
        print("Recursos liberados correctamente.")


if __name__ == "__main__":
    main()