"""Unitarias permanentes SCRUM-570 / QAG01-QAG03 (CP-01, CP-02, CP-03, CP-10a).

Regresion E01: ConexionStreaming debe instanciarse y cumplir el contrato
Filtro (propiedad abstracta `data` con getter y setter).

Uso desde la raiz del repo:
  python3 -m unittest tests.test_conexion_streaming -v
"""
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from Dominio.Filtros.ConexionStreaming import (
    ConexionStreaming,
    crearObsStreaming,
    crearMediaMTXStreaming,
)
from Dominio.Filtros.filtro import Filtro
from src.entidades.OpcionesMediaMTX import OpcionesMediaMTX


def crear_filtro(obs=None, streaming=None, bitacora=None, opciones=None, stop_event=None):
    return ConexionStreaming(
        obs=obs if obs is not None else MagicMock(),
        streaming=streaming if streaming is not None else MagicMock(),
        registroBitacora=bitacora,
        opcionesMediaMTX=opciones or OpcionesMediaMTX(
            delayInicialReconexion=0,
            jitter=0,
            maxIntentos=1,
        ),
        stop_event=stop_event,
    )


class ConexionStreamingContratoTest(unittest.TestCase):
    """QAG01: implementa Filtro con campo data y metodo process."""

    def setUp(self):
        # El filtro duerme tras iniciar OBS (estabilizacion de la transmision);
        # en pruebas se omite la espera real.
        self._parche = patch("Dominio.Filtros.ConexionStreaming.time.sleep")
        self._parche.start()
        self.addCleanup(self._parche.stop)

    def test_instancia_sin_type_error_e01(self):
        filtro = crear_filtro()
        self.assertIsInstance(filtro, Filtro)

    def test_data_inicial_none(self):
        self.assertIsNone(crear_filtro().data)

    def test_data_acepta_escritura(self):
        filtro = crear_filtro()
        transporte = object()
        filtro.data = transporte
        self.assertIs(filtro.data, transporte)

    def test_expone_process(self):
        self.assertTrue(callable(crear_filtro().process))


class ConexionStreamingProcessTest(unittest.TestCase):
    """QAG02: process(nBox) conecta via MediaMTX. QAG03: data viva continua."""

    def setUp(self):
        # El filtro duerme tras iniciar OBS (estabilizacion de la transmision);
        # en pruebas se omite la espera real.
        self._parche = patch("Dominio.Filtros.ConexionStreaming.time.sleep")
        self._parche.start()
        self.addCleanup(self._parche.stop)

    def test_conecta_con_el_box_indicado(self):
        obs, streaming = MagicMock(), MagicMock()
        transporte = object()
        streaming.conectar.return_value = transporte
        filtro = crear_filtro(obs=obs, streaming=streaming)

        resultado = filtro.process(3)

        streaming.conectar.assert_called_once_with(3)
        self.assertIs(resultado, transporte)

    def test_data_guarda_objeto_vivo_sin_copiar(self):
        streaming = MagicMock()
        transporte = object()
        streaming.conectar.return_value = transporte
        filtro = crear_filtro(streaming=streaming)

        filtro.process(1)

        self.assertIs(filtro.data, transporte)

    def test_fallo_conexion_limpia_data(self):
        streaming = MagicMock()
        streaming.conectar.return_value = object()
        filtro = crear_filtro(streaming=streaming)
        filtro.process(1)

        streaming.conectar.return_value = None
        self.assertIsNone(filtro.process(2))
        self.assertIsNone(filtro.data)

    def test_excepcion_conexion_no_expone_referencia_obsoleta(self):
        streaming = MagicMock()
        streaming.conectar.return_value = object()
        filtro = crear_filtro(streaming=streaming)
        filtro.process(1)

        streaming.conectar.side_effect = RuntimeError("MediaMTX caido")
        self.assertIsNone(filtro.process(1))
        self.assertIsNone(filtro.data)

    def test_reintenta_hasta_recibir_senal(self):
        streaming = MagicMock()
        transporte = object()
        streaming.conectar.side_effect = [None, transporte]
        opciones = OpcionesMediaMTX(
            delayInicialReconexion=0,
            jitter=0,
            maxIntentos=2,
        )
        filtro = crear_filtro(streaming=streaming, opciones=opciones)

        resultado = filtro.process(1)

        self.assertIs(resultado, transporte)
        self.assertEqual(streaming.conectar.call_count, 2)

    def test_interrumpe_reintentos_al_recibir_stop_event(self):
        streaming = MagicMock()
        streaming.conectar.return_value = None
        stop_event = MagicMock()
        stop_event.is_set.return_value = False
        stop_event.wait.side_effect = [False, True]
        opciones = OpcionesMediaMTX(delayInicialReconexion=0, jitter=0)
        filtro = crear_filtro(
            streaming=streaming,
            opciones=opciones,
            stop_event=stop_event,
        )

        self.assertIsNone(filtro.process(1))

        streaming.conectar.assert_called_once_with(1)
        self.assertEqual(stop_event.wait.call_count, 2)

    def test_inicia_obs_del_box_indicado_y_conecta_mediamtx(self):
        # SCRUM-572: process inicia la transmision del OBS del box antes de
        # conectar MediaMTX. El manejo de errores de OBS lo hace el adaptador
        # OBS y el pipeline, no este filtro (CP-10a movido de aqui).
        obs, streaming = MagicMock(), MagicMock()
        transporte = object()
        streaming.conectar.return_value = transporte
        filtro = crear_filtro(obs=obs, streaming=streaming)

        resultado = filtro.process(2)

        obs.iniciar.assert_called_once_with(2)
        self.assertIs(resultado, transporte)
        self.assertIs(filtro.data, transporte)


class FabricasStreamingTest(unittest.TestCase):
    def test_fabrica_obs_inyecta_creador_sin_adaptador_real(self):
        obs = MagicMock()
        self.assertIs(crearObsStreaming(creador=lambda bitacora: obs), obs)

    def test_fabrica_mediamtx_inyecta_creador_sin_adaptador_real(self):
        streaming = MagicMock()
        self.assertIs(
            crearMediaMTXStreaming(creador=lambda configs, opciones, bitacora: streaming),
            streaming,
        )


if __name__ == "__main__":
    unittest.main()
