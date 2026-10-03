import array
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from dotenv import load_dotenv

from Interfaces.IConsumidorAudiovisual import IConsumidorAudiovisual
from Adaptadores.MediaMTXAdaptador import MediaMTXAdaptador
from Adaptadores.Transporte.FabricaTransporte import FabricaTransporte
from Dominio.configuracionMediaMTX import (CANTIDAD_BOXES, boxesSinConfigurar,
                                          cargarConfiguracionesMediamtx, cargarOpcionesMediaMTX,
                                          resumenConfiguraciones)

try:
    from Dominio.startMediaMTX import MediaMTX
except Exception:  # pragma: no cover - el servicio MediaMTX puede no ser necesario
    MediaMTX = None


class ConsumidorDemostracion(IConsumidorAudiovisual):
    """Consumidor minimo que evidencia la senal lista para ASR y analisis acustico."""

    def __init__(self):
        self.__fotogramas = 0
        self.__bloques = 0
        self.__muestras = 0
        self.__energia = 0
        self.__ultimoInforme = time.monotonic()

    def recibir(self, trama):
        if trama.hayVideo:
            self.__fotogramas += 1
        if trama.hayAudio:
            self.__bloques += 1
            self.__muestras += trama.numeroMuestras
            muestras = array.array("h")
            muestras.frombytes(trama.audio)
            self.__energia += sum(m * m for m in muestras)
        ahora = time.monotonic()
        if ahora - self.__ultimoInforme >= 5.0:
            self.__ultimoInforme = ahora
            rms = (self.__energia / self.__muestras) ** 0.5 if self.__muestras else 0.0
            print(f"[SENAL] ultimo: {trama.toJSON}")
            print(f"[SENAL] acumulado: fotogramas={self.__fotogramas}, "
                  f"bloquesAudio={self.__bloques}, muestras={self.__muestras}, rms={rms:.1f}")
            self.__fotogramas = 0
            self.__bloques = 0
            self.__muestras = 0
            self.__energia = 0


def imprimirEstado(adaptador: MediaMTXAdaptador):
    for nBox, estado in adaptador.estados().items():
        print(f"[BOX {nBox}] {estado.toJSON}")


def main():
    load_dotenv()
    configuraciones = cargarConfiguracionesMediamtx()
    if not configuraciones:
        print("No hay boxes configurados para MediaMTX.")
        print("Defina MEDIAMTX_HOST y MEDIAMTX_CANAL_BOX1..5 en el archivo .env")
        print("Boxes sin configurar: " + ", ".join(str(b) for b in boxesSinConfigurar()))
        return 1

    opciones = cargarOpcionesMediaMTX()
    print("Boxes configurados:")
    for linea in resumenConfiguraciones(configuraciones):
        print(f"  - {linea}")
    print(f"Ajustes de recepcion: {opciones.toJSON}")
    fabrica = FabricaTransporte(opciones.transportePreferido)
    print(f"Transportes disponibles: {fabrica.nombresDisponibles(opciones.ffmpegPath)}")

    servicio = None
    if os.getenv("INICIAR_MEDIAMTX", "False").lower() in ("1", "true", "t", "yes", "si", "sí"):
        if MediaMTX is None:
            print("No se pudo cargar el lanzador de MediaMTX; se continua sin iniciar el servicio.")
        else:
            try:
                servicio = MediaMTX()
                servicio.iniciarMediaMTX()
                print("Servicio MediaMTX iniciado.")
            except Exception as error:
                print(f"No se pudo iniciar MediaMTX: {error}")

    consumidor = ConsumidorDemostracion()
    adaptador = MediaMTXAdaptador(configuraciones, opciones=opciones,
                                  consumidores=[consumidor])
    adaptador.iniciar()
    duracion = float(os.getenv("MEDIAMTX_DURACION_SEGUNDOS", "0") or 0)
    limite = time.monotonic() + duracion if duracion > 0 else None
    try:
        while limite is None or time.monotonic() < limite:
            time.sleep(5)
            imprimirEstado(adaptador)
        print("\nDuracion de la demo completada.")
    except KeyboardInterrupt:
        print("\nDeteniendo la recepcion...")
    finally:
        adaptador.detenerTodos()
        if servicio is not None:
            try:
                servicio.detener()
            except Exception:
                pass
    imprimirEstado(adaptador)
    return 0


if __name__ == "__main__":
    sys.exit(main())