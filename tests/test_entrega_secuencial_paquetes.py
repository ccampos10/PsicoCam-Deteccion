"""Pruebas SCRUM-410 / SCRUM-726 a SCRUM-729: entrega ordenada de los paquetes
de conversacion (tramas de audio) antes de su procesamiento.

SCRUM-726: modulo completo. Simula el envio continuo de multiples fragmentos
           (ffmpeg simulado entregando bloques PCM por stdout) y comprueba el
           orden de llegada.
SCRUM-727: EntregaSecuencialTest   (indices consecutivos, sin huecos ni repetidos)
SCRUM-728: SinPerdidasTest         (no hay perdidas importantes de fragmentos)
SCRUM-729: EntregaOrdenadaTest     (orden estricto y paso entre componentes)

No requiere ffmpeg, MediaMTX ni red: TransporteFFmpeg se alimenta con un
stdout simulado y los hilos lectores reales del transporte.

Uso desde la raiz del repo:
  python -m unittest tests.test_entrega_secuencial_paquetes -v
"""
import queue
import struct
import sys
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

RAIZ = Path(__file__).parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "src"))

from Adaptadores.Transporte.TransporteFFmpeg import TransporteFFmpeg
from Dominio.Filtros.ObtenerAudio import ObtenerAudio
from Dominio.Filtros.PrepararAudio import PrepararAudio
from entidades.TramaAudiovisual import TramaAudiovisual
# Misma clase que usa TransporteFFmpeg (importa via "src."), necesaria para el except.
from src.Interfaces.ITransporteAudiovisual import ErrorTransporte

MUESTREO = 16000
CANALES = 1
BYTES_BLOQUE = 640                                        # 20 ms de PCM s16le mono a 16 kHz
DURACION_BLOQUE = BYTES_BLOQUE / 2 / MUESTREO / CANALES   # 0.02 s
TOTAL_FRAGMENTOS = 300
TOLERANCIA_PERDIDA = 0.0   # fraccion maxima de fragmentos perdidos en condiciones nominales


# --- utilidades --------------------------------------------------------------

def bloque_pcm(valor: int) -> bytes:
    """Bloque PCM s16le cuyo contenido identifica al fragmento (valor repetido)."""
    return struct.pack("<h", valor) * (BYTES_BLOQUE // 2)


def valor_de(audio: bytes) -> int:
    return struct.unpack("<h", audio[:2])[0]


def bloques_numerados(cantidad: int) -> list:
    """Fragmentos 1..cantidad; el contenido de cada uno es su numero de envio."""
    return [bloque_pcm(i) for i in range(1, cantidad + 1)]


PCM_VOZ = bloque_pcm(8000)           # RMS ~0.24, por encima del umbral de silencio
PCM_SILENCIO = bytes(BYTES_BLOQUE)   # RMS 0


class FlujoSimulado:
    """Hace de stdout de ffmpeg: entrega un bloque por cada read()."""

    def __init__(self, bloques, pausa: float = 0.0):
        self.__bloques = list(bloques)
        self.__pausa = pausa
        self.cerrado = False

    def read(self, cantidad):
        if not self.__bloques:
            return b""
        time.sleep(self.__pausa)   # con 0 solo cede el hilo, simulando envio continuo
        return self.__bloques.pop(0)

    def close(self):
        self.cerrado = True


class ProcesoFalso:
    """Reemplazo minimo de subprocess.Popen: siempre 'vivo' hasta cerrar."""

    def __init__(self, stdout):
        self.stdout = stdout
        self.stderr = None
        self.stdin = None
        self.returncode = None

    def poll(self):
        return None

    def terminate(self):
        self.returncode = 0

    def kill(self):
        self.returncode = -9

    def wait(self, timeout=None):
        return 0


def consumir(flujo, cantidad: int, limite: float = 10.0) -> list:
    """Lee hasta ``cantidad`` tramas del flujo vivo (o hasta agotar el limite)."""
    recibidas = []
    fin = time.monotonic() + limite
    for trama in flujo:
        recibidas.append(trama)
        if len(recibidas) >= cantidad or time.monotonic() > fin:
            break
    return recibidas


def con_retardo(flujo, cada: int = 25, pausa: float = 0.01):
    """Simula un consumidor lento que se detiene cada ``cada`` tramas."""
    for i, trama in enumerate(flujo, start=1):
        if i % cada == 0:
            time.sleep(pausa)
        yield trama


def drenar(transporte) -> list:
    """Lee todo lo encolado; termina cuando el transporte avisa que el flujo se agoto."""
    recibidas = []
    try:
        for trama in transporte.tramas():
            recibidas.append(trama)
    except ErrorTransporte:
        pass
    return recibidas


class TransporteSimuladoTestCase(unittest.TestCase):
    """Base: arma un TransporteFFmpeg real alimentado por un stdout simulado."""

    def armar_transporte(self, bloques, cola_maxima: int = 1000, pausa: float = 0.0):
        config = SimpleNamespace(nBox=1, url="srt://prueba", protocolo="srt")
        opciones = SimpleNamespace(
            bytesPorBloqueAudio=BYTES_BLOQUE,
            muestreoAudio=MUESTREO,
            canalesAudio=CANALES,
            colaMaxima=cola_maxima,
            timeoutSinDatos=2.0,
        )
        transporte = TransporteFFmpeg(config, opciones)
        flujo = FlujoSimulado(bloques, pausa)
        # Estado equivalente al de abrir() sin lanzar ffmpeg real.
        transporte._TransporteFFmpeg__proceso = ProcesoFalso(flujo)
        transporte._TransporteFFmpeg__cola = queue.Queue(maxsize=cola_maxima)
        transporte._TransporteFFmpeg__activo = True
        transporte._TransporteFFmpeg__leyendoAudio = True
        transporte._TransporteFFmpeg__ultimoDato = time.monotonic()
        hilo = threading.Thread(target=transporte._TransporteFFmpeg__leerAudio, daemon=True)
        self.addCleanup(hilo.join, 2.0)
        self.addCleanup(transporte.cerrar)
        return transporte, hilo


# --- SCRUM-727 ---------------------------------------------------------------

class EntregaSecuencialTest(TransporteSimuladoTestCase):
    """SCRUM-727: los fragmentos se entregan de forma secuencial."""

    def test_indices_consecutivos_sin_huecos_ni_repetidos(self):
        transporte, hilo = self.armar_transporte(bloques_numerados(TOTAL_FRAGMENTOS))
        hilo.start()

        recibidas = consumir(transporte.tramas(), TOTAL_FRAGMENTOS)

        self.assertEqual([t.indice for t in recibidas],
                         list(range(1, TOTAL_FRAGMENTOS + 1)))

    def test_secuencia_se_mantiene_con_consumidor_lento(self):
        transporte, hilo = self.armar_transporte(bloques_numerados(TOTAL_FRAGMENTOS))
        hilo.start()

        recibidas = consumir(con_retardo(transporte.tramas()), TOTAL_FRAGMENTOS)

        self.assertEqual([t.indice for t in recibidas],
                         list(range(1, TOTAL_FRAGMENTOS + 1)))

    def test_cada_trama_conserva_formato_del_flujo(self):
        transporte, hilo = self.armar_transporte(bloques_numerados(20))
        hilo.start()

        for trama in consumir(transporte.tramas(), 20):
            self.assertEqual(len(trama.audio), BYTES_BLOQUE)
            self.assertEqual(trama.muestreo, MUESTREO)
            self.assertEqual(trama.canales, CANALES)
            self.assertAlmostEqual(trama.duracionAudio, DURACION_BLOQUE)


# --- SCRUM-729 ---------------------------------------------------------------

class EntregaOrdenadaTest(TransporteSimuladoTestCase):
    """SCRUM-729: los fragmentos llegan en el orden en que se enviaron."""

    def test_indices_estrictamente_crecientes_y_contenido_corresponde_al_indice(self):
        transporte, hilo = self.armar_transporte(bloques_numerados(TOTAL_FRAGMENTOS))
        hilo.start()

        recibidas = consumir(transporte.tramas(), TOTAL_FRAGMENTOS)

        indices = [t.indice for t in recibidas]
        self.assertEqual(len(recibidas), TOTAL_FRAGMENTOS)
        self.assertTrue(all(a < b for a, b in zip(indices, indices[1:])))
        # El fragmento N enviado es el que llega con indice N (no se cruzan datos).
        for trama in recibidas:
            self.assertEqual(valor_de(trama.audio), trama.indice)

    def test_marcas_de_tiempo_no_decrecen(self):
        transporte, hilo = self.armar_transporte(bloques_numerados(TOTAL_FRAGMENTOS))
        hilo.start()

        recibidas = consumir(transporte.tramas(), TOTAL_FRAGMENTOS)

        tiempos = [t.tiempo for t in recibidas]
        self.assertTrue(all(a <= b for a, b in zip(tiempos, tiempos[1:])))

    def test_obtener_audio_no_reordena_el_flujo(self):
        # Paso entre componentes: ConexionStreaming -> ObtenerAudio.
        transporte, hilo = self.armar_transporte(bloques_numerados(TOTAL_FRAGMENTOS))
        obtener = ObtenerAudio()
        obtener.process(transporte)
        hilo.start()

        recibidas = consumir(obtener.data, TOTAL_FRAGMENTOS)

        self.assertEqual([t.indice for t in recibidas],
                         list(range(1, TOTAL_FRAGMENTOS + 1)))


def crear_trama(indice: int, audio: bytes) -> TramaAudiovisual:
    # Tiempo contiguo: evita que PrepararAudio detecte saltos temporales.
    return TramaAudiovisual(nBox=1, audio=audio, muestreo=MUESTREO, canales=CANALES,
                            tiempo=(indice - 1) * DURACION_BLOQUE, indice=indice)


def crear_preparar() -> PrepararAudio:
    # Parametros explicitos para no depender de variables de entorno.
    return PrepararAudio(duracionVentanaSegundos=6.0,
                         muestreoObjetivo=MUESTREO,
                         duracionMinimaSegundos=4.0,
                         duracionMaximaSegundos=10.0,
                         duracionPausaCorteSegundos=0.40,
                         umbralSilencioRms=0.01)


def conectar_obtener_audio(fuente) -> ObtenerAudio:
    transporte = MagicMock()
    transporte.tramas.return_value = (t for t in fuente)   # generador vivo, no lista
    obtener = ObtenerAudio()
    obtener.process(transporte)
    return obtener


class PasoEntreComponentesTest(unittest.TestCase):
    """SCRUM-729 / SCRUM-728: ObtenerAudio -> PrepararAudio conserva orden y fragmentos."""

    def test_voz_continua_ventanas_contiguas_sin_perdida_en_los_cortes(self):
        # Habla de corrido: PrepararAudio corta en el valle acustico y deja el
        # resto en su buffer; la siguiente ventana debe continuar justo ahi.
        fuente = [crear_trama(i, PCM_VOZ) for i in range(1, 3001)]
        obtener = conectar_obtener_audio(fuente)
        preparar = crear_preparar()

        ventanas = []
        for _ in range(3):
            ventana = preparar.process(obtener.data)
            self.assertIsNotNone(ventana)
            ventanas.append(ventana)

        for ventana in ventanas:
            indices = [t.indice for t in ventana.tramas]
            self.assertEqual(indices, list(range(indices[0], indices[0] + len(indices))))
            self.assertEqual((ventana.indiceInicial, ventana.indiceFinal),
                             (indices[0], indices[-1]))
            self.assertEqual(ventana.cantidadTramas, len(indices))

        self.assertEqual(ventanas[0].indiceInicial, 1)
        for anterior, siguiente in zip(ventanas, ventanas[1:]):
            self.assertEqual(siguiente.indiceInicial, anterior.indiceFinal + 1)

    def test_con_pausas_solo_se_descarta_silencio_y_el_orden_se_mantiene(self):
        # PrepararAudio recorta el silencio muerto previo a la voz (diseno actual);
        # lo que nunca debe perderse ni repetirse es audio con voz.
        fuente = []
        indice = 0
        for _ in range(6):
            for _ in range(int(5.0 / DURACION_BLOQUE)):
                indice += 1
                fuente.append(crear_trama(indice, PCM_VOZ))
            for _ in range(int(0.8 / DURACION_BLOQUE)):
                indice += 1
                fuente.append(crear_trama(indice, PCM_SILENCIO))
        silenciosos = {t.indice for t in fuente if t.audio == PCM_SILENCIO}

        obtener = conectar_obtener_audio(fuente)
        preparar = crear_preparar()
        entregados = []
        for _ in range(4):
            ventana = preparar.process(obtener.data)
            self.assertIsNotNone(ventana)
            entregados.extend(t.indice for t in ventana.tramas)

        self.assertTrue(all(a < b for a, b in zip(entregados, entregados[1:])))
        faltantes = set(range(1, entregados[-1] + 1)) - set(entregados)
        self.assertTrue(faltantes <= silenciosos,
                        f"se perdieron fragmentos con voz: {sorted(faltantes - silenciosos)[:10]}")


# --- SCRUM-728 ---------------------------------------------------------------

class SinPerdidasTest(TransporteSimuladoTestCase):
    """SCRUM-728: no existen perdidas importantes de fragmentos de audio."""

    def test_sin_perdidas_con_consumo_continuo(self):
        transporte, hilo = self.armar_transporte(bloques_numerados(TOTAL_FRAGMENTOS))
        hilo.start()

        recibidas = consumir(transporte.tramas(), TOTAL_FRAGMENTOS)

        perdida = (TOTAL_FRAGMENTOS - len(recibidas)) / TOTAL_FRAGMENTOS
        self.assertLessEqual(perdida, TOLERANCIA_PERDIDA)
        metricas = transporte.metricas()
        self.assertEqual(metricas["tramasAudio"], TOTAL_FRAGMENTOS)
        self.assertEqual(metricas["descartadas"], 0)
        self.assertEqual(metricas["bytesAudio"], TOTAL_FRAGMENTOS * BYTES_BLOQUE)

    def test_el_audio_recibido_es_identico_al_enviado(self):
        bloques = bloques_numerados(TOTAL_FRAGMENTOS)
        transporte, hilo = self.armar_transporte(bloques)
        hilo.start()

        recibidas = consumir(transporte.tramas(), TOTAL_FRAGMENTOS)

        self.assertEqual(b"".join(t.audio for t in recibidas), b"".join(bloques))

    def test_bloque_final_incompleto_se_descarta_sin_desalinear(self):
        bloques = bloques_numerados(50) + [bloque_pcm(51)[:BYTES_BLOQUE // 2]]
        transporte, hilo = self.armar_transporte(bloques)
        hilo.start()
        hilo.join(5.0)

        recibidas = drenar(transporte)

        self.assertEqual([t.indice for t in recibidas], list(range(1, 51)))
        self.assertTrue(all(len(t.audio) == BYTES_BLOQUE for t in recibidas))

    def test_saturacion_descarta_lo_mas_antiguo_y_lo_contabiliza(self):
        # Si el consumidor no avanza y la cola se llena, la perdida debe quedar
        # registrada en las metricas y lo que sobrevive debe seguir en orden.
        cola, total = 10, 200
        transporte, hilo = self.armar_transporte(bloques_numerados(total), cola_maxima=cola)
        hilo.start()
        hilo.join(5.0)
        self.assertFalse(hilo.is_alive())

        recibidas = drenar(transporte)

        indices = [t.indice for t in recibidas]
        metricas = transporte.metricas()
        self.assertEqual(metricas["tramasAudio"], total)
        self.assertGreater(metricas["descartadas"], 0)
        self.assertEqual(len(recibidas) + metricas["descartadas"], total)
        self.assertEqual(indices, sorted(indices))
        self.assertEqual(indices, list(range(total - cola + 1, total + 1)))


if __name__ == "__main__":
    unittest.main()
