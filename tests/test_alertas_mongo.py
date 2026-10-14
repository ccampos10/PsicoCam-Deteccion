"""Unitarias permanentes SCRUM-589 / QAG07-QAG09 (CP-07, CP-08).

QAG07: AlertasMongo implementa IRegistroAlertas.
QAG08/E02: URI y BD configurables; acepta MONGO_URI y MONGODB_URI con
precedencia documentada y advierte al usar el default local.
QAG09: documento `alertas` con los 8 datos del diagrama (con cliente mock;
el insert real en Atlas es manual, ver CP-09).

Uso desde la raiz del repo:
  python3 -m unittest tests.test_alertas_mongo -v
"""
import sys
import unittest
import warnings
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from Adaptadores.AlertasMongo import AlertasMongo, BD_POR_DEFECTO, URI_POR_DEFECTO
from entidades.Alerta import Alerta, CategoriaAlerta, NivelAlerta
from Interfaces.IRegistroAlertas import IRegistroAlertas

ENV_LIMPIO = {"MONGO_URI": None, "MONGODB_URI": None,
              "MONGO_DB_NAME": None, "MONGODB_DATABASE": None}


def cliente_mock(inserted_id="id-prueba"):
    cliente = MagicMock()
    coleccion = MagicMock()
    resultado = MagicMock()
    resultado.inserted_id = inserted_id
    coleccion.insert_one.return_value = resultado
    cliente.__getitem__.return_value.__getitem__.return_value = coleccion
    return cliente, coleccion


def alerta_ejemplo():
    return Alerta(datetime(2026, 10, 13, 12, 0, 0), 2, CategoriaAlerta.RS,
                  NivelAlerta.ALTO, "sup@clinica.cl", "ayuda por favor")


class AlertasMongoContratoTest(unittest.TestCase):
    """QAG07."""

    def test_implementa_iregistro_alertas(self):
        self.assertIsInstance(AlertasMongo.__new__(AlertasMongo), IRegistroAlertas)

    def test_expone_registrar(self):
        self.assertTrue(callable(AlertasMongo.registrar))


class AlertasMongoEnvTest(unittest.TestCase):
    """QAG08 + E02 (con cliente mock: no abre conexion real)."""

    @patch.dict("os.environ", {"MONGODB_URI": "mongodb://solo-mongodb-uri:27017"}, clear=True)
    def test_acepta_solo_mongodb_uri(self):
        adaptador = AlertasMongo(cliente=MagicMock())
        self.assertEqual(adaptador._AlertasMongo__uri,
                         "mongodb://solo-mongodb-uri:27017")

    @patch.dict("os.environ", {"MONGO_URI": "mongodb://mongo-uri:27017",
                               "MONGODB_URI": "mongodb://otra:27017"}, clear=True)
    def test_precedencia_mongo_uri_sobre_mongodb_uri(self):
        adaptador = AlertasMongo(cliente=MagicMock())
        self.assertEqual(adaptador._AlertasMongo__uri, "mongodb://mongo-uri:27017")

    @patch.dict("os.environ", {}, clear=True)
    def test_sin_vars_usa_default_y_advierte(self):
        with warnings.catch_warnings(record=True) as avisos:
            warnings.simplefilter("always")
            adaptador = AlertasMongo(cliente=MagicMock())
        self.assertEqual(adaptador._AlertasMongo__uri, URI_POR_DEFECTO)
        self.assertTrue(any("MONGO" in str(a.message) for a in avisos))

    @patch.dict("os.environ", {"MONGODB_DATABASE": "bd_fallback"}, clear=True)
    def test_bd_acepta_mongodb_database(self):
        self.assertEqual(AlertasMongo(cliente=MagicMock()).nombre_bd, "bd_fallback")

    @patch.dict("os.environ", {"MONGO_DB_NAME": "bd_principal",
                               "MONGODB_DATABASE": "bd_fallback"}, clear=True)
    def test_bd_precedencia_mongo_db_name(self):
        self.assertEqual(AlertasMongo(cliente=MagicMock()).nombre_bd, "bd_principal")

    @patch.dict("os.environ", {}, clear=True)
    def test_bd_default(self):
        self.assertEqual(AlertasMongo(cliente=MagicMock()).nombre_bd, BD_POR_DEFECTO)

    def test_parametro_explicito_gana_al_env(self):
        with patch.dict("os.environ", {"MONGO_URI": "mongodb://env:27017"}, clear=True):
            adaptador = AlertasMongo(uri="mongodb://explicita:27017",
                                     nombre_bd="bd_explicita", cliente=MagicMock())
        self.assertEqual(adaptador._AlertasMongo__uri, "mongodb://explicita:27017")
        self.assertEqual(adaptador.nombre_bd, "bd_explicita")


class AlertasMongoDocumentoTest(unittest.TestCase):
    """QAG09: 8 campos del diagrama de clases."""

    def test_registra_documento_con_formato_del_diagrama(self):
        cliente, coleccion = cliente_mock(inserted_id="abc123")
        adaptador = AlertasMongo(nombre_bd="psicocam_qa", cliente=cliente)

        identificador = adaptador.registrar(alerta_ejemplo())

        self.assertEqual(identificador, "abc123")
        documento = coleccion.insert_one.call_args.args[0]
        self.assertEqual(set(documento),
                         {"numero_BOX", "tipo_alerta", "nivel_urgencia",
                          "fecha_hora_gen", "clasificacion", "correo_destino",
                          "fecha_hora_clas", "conversacion"})
        self.assertEqual(documento["numero_BOX"], 2)
        self.assertEqual(documento["tipo_alerta"], "RS")
        self.assertEqual(documento["nivel_urgencia"], "Rojo")
        self.assertEqual(documento["fecha_hora_gen"], "2026-10-13T12:00:00")
        self.assertEqual(documento["correo_destino"], "sup@clinica.cl")
        self.assertEqual(documento["conversacion"],
                         [{"persona": "desconocido", "frase": "ayuda por favor",
                           "detectado": True}])

    def test_mapea_niveles_al_semaforo_de_mongo(self):
        cliente, coleccion = cliente_mock()
        adaptador = AlertasMongo(cliente=cliente)
        for nivel, esperado in [(NivelAlerta.ALTO, "Rojo"),
                                (NivelAlerta.MEDIO, "Amarillo"),
                                (NivelAlerta.BAJO, "Verde")]:
            alerta = Alerta(datetime(2026, 10, 13), 1, CategoriaAlerta.VD,
                            nivel, "s@c.cl", "x")
            adaptador.registrar(alerta)
            self.assertEqual(coleccion.insert_one.call_args.args[0]["nivel_urgencia"],
                             esperado)

    def test_conversacion_vacia_sin_fragmento(self):
        cliente, coleccion = cliente_mock()
        alerta = Alerta(datetime(2026, 10, 13), 1, CategoriaAlerta.RS,
                        NivelAlerta.BAJO, "s@c.cl", "")
        AlertasMongo(cliente=cliente).registrar(alerta)
        self.assertEqual(coleccion.insert_one.call_args.args[0]["conversacion"], [])


if __name__ == "__main__":
    unittest.main()
