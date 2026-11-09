import os
import sys
import tempfile
import unittest
from datetime import datetime
from unittest.mock import patch

import joblib

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from src.Dominio.Filtros.clasificacion import (
    CARACTERISTICAS,
    CAMPOS_LLM,
    Clasificacion,
    ErrorClasificacion,
)
from src.entidades.Alerta import Alerta, CategoriaAlerta, NivelAlerta


class ModeloFalso:
    def __init__(self, salida):
        self.salida = salida
        self.entradas = []

    def predict(self, X):
        self.entradas.append(X)
        return self.salida


class ModeloQueNoDebeUsarse:
    def predict(self, X):
        raise AssertionError("El modelo no debe usarse en las reglas rojas del diagrama.")


class ModeloQueFalla:
    def predict(self, X):
        raise RuntimeError("fallo simulado")


def datos(**llm):
    clasificacion = {campo: False for campo in CAMPOS_LLM}
    clasificacion.update(llm)
    return {
        "clasificacionLLM": clasificacion,
        "parametros": {
            "f0Media": 120.0,
            "f0Desviacion": 10.0,
            "jitter": 0.005,
            "f1": 700.0,
            "f2": 1200.0,
            "f3": 2600.0,
            "tramasVoz": 100,
        },
        "supervisor": "supervisor@ejemplo.cl",
        "nBox": 2,
        "fragmentoConversacion": "fragmento de prueba",
    }


class TestClasificacion(unittest.TestCase):

    def test_data_inicial_es_none(self):
        filtro = Clasificacion(modelo=ModeloFalso(["Bajo"]))
        self.assertIsNone(filtro.data)

    def test_vd_genera_alerta_roja_sin_consultar_modelo(self):
        filtro = Clasificacion(modelo=ModeloQueNoDebeUsarse())

        alerta = filtro.process(datos(esVD=True))

        self.assertIsInstance(alerta, Alerta)
        self.assertIs(alerta, filtro.data)
        self.assertEqual(alerta.nivel, NivelAlerta.ALTO)
        self.assertEqual(alerta.categoria, CategoriaAlerta.VD)
        self.assertEqual(alerta.supervisor, "supervisor@ejemplo.cl")
        self.assertEqual(alerta.nBox, 2)
        self.assertEqual(alerta.fragmentoConversacion, "fragmento de prueba")
        self.assertIsInstance(alerta.fecha, datetime)

    def test_planificado_genera_alerta_roja_sin_consultar_modelo(self):
        filtro = Clasificacion(modelo=ModeloQueNoDebeUsarse())

        alerta = filtro.process(datos(estaPlanificado=True))

        self.assertIsInstance(alerta, Alerta)
        self.assertEqual(alerta.nivel, NivelAlerta.ALTO)
        self.assertEqual(alerta.categoria, CategoriaAlerta.RS)

    def test_vd_tiene_prioridad_sobre_planificado(self):
        filtro = Clasificacion(modelo=ModeloQueNoDebeUsarse())

        alerta = filtro.process(datos(esVD=True, estaPlanificado=True))

        self.assertEqual(alerta.categoria, CategoriaAlerta.VD)

    def test_modelo_predice_nivel_y_genera_alerta(self):
        modelo = ModeloFalso(["Medio"])
        filtro = Clasificacion(modelo=modelo)

        alerta = filtro.process(datos(temaSuicida=True))

        self.assertIsInstance(alerta, Alerta)
        self.assertEqual(alerta.nivel, NivelAlerta.MEDIO)
        self.assertEqual(alerta.categoria, CategoriaAlerta.RS)
        self.assertEqual(len(modelo.entradas), 1)
        vector = modelo.entradas[0][0]
        self.assertEqual(len(vector), len(CARACTERISTICAS))
        self.assertEqual(vector[:7], [120.0, 10.0, 0.005, 700.0, 1200.0, 2600.0, 100.0])
        self.assertEqual(vector[CARACTERISTICAS.index("temaSuicida")], 1.0)

    def test_modelo_puede_devolver_dict_con_categoria(self):
        filtro = Clasificacion(
            modelo=ModeloFalso([{"nivel": "Bajo", "categoria": "VD"}])
        )

        alerta = filtro.process(datos())

        self.assertEqual(alerta.nivel, NivelAlerta.BAJO)
        self.assertEqual(alerta.categoria, CategoriaAlerta.VD)

    def test_modelo_puede_devolver_entero(self):
        filtro = Clasificacion(modelo=ModeloFalso([2]))

        alerta = filtro.process(datos())

        self.assertEqual(alerta.nivel, NivelAlerta.MEDIO)

    def test_modelo_puede_devolver_tupla_nivel_categoria(self):
        filtro = Clasificacion(modelo=ModeloFalso(("Medio", "VD")))

        alerta = filtro.process(datos())

        self.assertEqual(alerta.nivel, NivelAlerta.MEDIO)
        self.assertEqual(alerta.categoria, CategoriaAlerta.VD)

    def test_modelo_sin_alerta_deja_data_en_none(self):
        filtro = Clasificacion(modelo=ModeloFalso(["sin_alerta"]))

        self.assertIsNone(filtro.process(datos()))
        self.assertIsNone(filtro.data)

    def test_modelo_none_deja_data_en_none(self):
        filtro = Clasificacion(modelo=ModeloFalso([None]))

        self.assertIsNone(filtro.process(datos()))
        self.assertIsNone(filtro.data)

    def test_supervisor_y_nbox_pueden_venir_del_constructor(self):
        entrada = datos()
        del entrada["supervisor"]
        del entrada["nBox"]
        filtro = Clasificacion(
            modelo=ModeloFalso(["Alto"]),
            supervisor="otro@ejemplo.cl",
            nBox=5,
        )

        alerta = filtro.process(entrada)

        self.assertEqual(alerta.supervisor, "otro@ejemplo.cl")
        self.assertEqual(alerta.nBox, 5)

    def test_fragmento_se_toma_desde_la_salida_del_llm(self):
        entrada = datos()
        del entrada["fragmentoConversacion"]
        entrada["clasificacionLLM"]["fragmentoDeInteres"] = "frase relevante"
        filtro = Clasificacion(modelo=ModeloFalso(["Medio"]))

        alerta = filtro.process(entrada)

        self.assertEqual(alerta.fragmentoConversacion, "frase relevante")

    def test_sin_modelo_ni_ruta_lanza_error(self):
        with patch.dict(os.environ, {"MODELO_CLASIFICACION_RUTA": "", "CLASIFICACION_MODELO_RUTA": ""}):
            with self.assertRaises(ErrorClasificacion):
                Clasificacion()

    def test_carga_modelo_preentrenado_desde_ruta_joblib(self):
        with tempfile.TemporaryDirectory() as directorio:
            ruta = os.path.join(directorio, "modelo.joblib")
            joblib.dump(ModeloFalso(["Bajo"]), ruta)

            filtro = Clasificacion(rutaModelo=ruta)
            alerta = filtro.process(datos())

        self.assertIsInstance(filtro.modelo, ModeloFalso)
        self.assertIsInstance(alerta, Alerta)
        self.assertEqual(alerta.nivel, NivelAlerta.BAJO)

    def test_carga_modelo_desde_variable_de_entorno(self):
        with tempfile.TemporaryDirectory() as directorio:
            ruta = os.path.join(directorio, "modelo.joblib")
            joblib.dump(ModeloFalso(["Medio"]), ruta)

            with patch.dict(os.environ, {"MODELO_CLASIFICACION_RUTA": ruta}):
                filtro = Clasificacion()

            alerta = filtro.process(datos())

        self.assertIsInstance(alerta, Alerta)
        self.assertEqual(alerta.nivel, NivelAlerta.MEDIO)

    def test_ruta_inexistente_lanza_error(self):
        with self.assertRaises(ErrorClasificacion):
            Clasificacion(rutaModelo="/ruta/que/no/existe/modelo.joblib")

    def test_archivo_joblib_sin_predict_es_rechazado(self):
        with tempfile.TemporaryDirectory() as directorio:
            ruta = os.path.join(directorio, "modelo.joblib")
            joblib.dump({"no": "es un modelo"}, ruta)

            with self.assertRaises(ErrorClasificacion):
                Clasificacion(rutaModelo=ruta)

    def test_modelo_que_falla_lanza_error_y_deja_data_en_none(self):
        filtro = Clasificacion(modelo=ModeloQueFalla())

        with self.assertRaises(ErrorClasificacion):
            filtro.process(datos())
        self.assertIsNone(filtro.data)

    def test_modelo_sin_predict_es_rechazado(self):
        with self.assertRaises(TypeError):
            Clasificacion(modelo=object())

    def test_entrada_invalida(self):
        filtro = Clasificacion(modelo=ModeloFalso(["Bajo"]))

        with self.assertRaises(TypeError):
            filtro.process("no es un diccionario")
        with self.assertRaises(ValueError):
            filtro.process({})
        with self.assertRaises(ValueError):
            filtro.process({"clasificacionLLM": {}, "parametros": {}})

    def test_salida_del_modelo_no_reconocida(self):
        filtro = Clasificacion(modelo=ModeloFalso(["nivel_inventado"]))

        with self.assertRaises(ErrorClasificacion):
            filtro.process(datos())


if __name__ == "__main__":
    unittest.main()
