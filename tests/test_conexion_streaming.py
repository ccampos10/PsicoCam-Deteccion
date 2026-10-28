"""Unitarias permanentes SCRUM-570 / QAG01-QAG03 (CP-01, CP-02, CP-03, CP-10a).

Regresion E01: ConexionStreaming debe instanciarse y cumplir el contrato
Filtro (propiedad abstracta `data` con getter y setter).

Uso desde la raiz del repo:
  python3 -m unittest tests.test_conexion_streaming -v
"""
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from Dominio.Filtros.ConexionStreaming import (
    ConexionStreaming,
    crearConexionStreaming,
)
from Dominio.Filtros.filtro import Filtro


def crear_filtro(obs=None, streaming=None, bitacora=None):
    return ConexionStreaming(
        obs=obs if obs is not None else MagicMock(),
        streaming=streaming if streaming is not None else MagicMock(),
        registroBitacora=bitacora,
    )


class ConexionStreamingContratoTest(unittest.TestCase):
    """QAG01: implementa Filtro con campo data y metodo process."""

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

    def test_conecta_con_el_box_indicado(self):
        obs, streaming = MagicMock(), MagicMock()
        transporte = object()
        obs.iniciar.return_value = True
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

    def test_inicia_obs_del_box_y_sigue_si_obs_falla(self):
        # SCRUM-572 dentro del filtro: no deja al box sin recepcion por un
        # error de publicacion; el fallo queda en ultimoErrorObs (CP-10a).
        obs, streaming = MagicMock(), MagicMock()
        bitacora = MagicMock()
        transporte = object()
        obs.iniciar.side_effect = RuntimeError("OBS caido")
        streaming.conectar.return_value = transporte
        filtro = crear_filtro(obs=obs, streaming=streaming, bitacora=bitacora)

        resultado = filtro.process(2)

        obs.iniciar.assert_called_once_with(2)
        self.assertIsNotNone(filtro.ultimoErrorObs)
        bitacora.registrar.assert_called_once()
        self.assertIs(resultado, transporte)
        self.assertIs(filtro.data, transporte)


class CrearConexionStreamingTest(unittest.TestCase):
    def test_fabrica_inyecta_creadores_sin_adaptadores_reales(self):
        obs, streaming = MagicMock(), MagicMock()
        filtro = crearConexionStreaming(
            creadorObs=lambda configs, bitacora: obs,
            creadorStreaming=lambda configs, opciones, bitacora: streaming,
        )
        self.assertIsInstance(filtro, Filtro)
        transporte = object()
        streaming.conectar.return_value = transporte
        self.assertIs(filtro.process(5), transporte)


if __name__ == "__main__":
    unittest.main()
