import json
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from Dominio.Filtros.contextoLlama import CAMPOS, ContextoLlama, ErrorContextoLlama
from Dominio.Filtros.filtro import Filtro
from Dominio.Filtros.sincronizacion import Sincronizacion


def salida(**cambios):
    resultado = dict.fromkeys(CAMPOS, False)
    resultado.update(rolesIdentificados=True, **cambios)
    return resultado


def respuesta(resultado=None):
    return {"done": True, "done_reason": "stop", "message": {
        "content": json.dumps(resultado if resultado is not None else salida())}}


class ContextoLlamaTest(unittest.TestCase):
    def setUp(self):
        self.entrada = [{"Persona1": "¿Cómo te has sentido?"}, {"Persona2": "Me siento mejor."}]
        self.cliente = MagicMock(return_value=respuesta())
        self.filtro = ContextoLlama(cliente=self.cliente)

    def test_implementa_filtro_y_guarda_booleanos(self):
        self.assertIsInstance(self.filtro, Filtro)
        self.assertIsNone(self.filtro.data)
        resultado = self.filtro.process(self.entrada)
        self.assertEqual(resultado, {"analisisDisponible": True, **salida()})
        self.assertEqual(self.filtro.data, resultado)
        self.assertTrue(all(type(v) is bool for v in resultado.values()))
        resultado["analisisDisponible"] = False
        self.assertTrue(self.filtro.data["analisisDisponible"])

    def test_recibe_directamente_salida_de_sincronizacion(self):
        entrada = Sincronizacion().process([{1: "Hola"}, {3: "Buenos días"}],
                                          [{0: "Persona1"}, {2: "Persona2"}])
        self.filtro.process(entrada)
        enviado = json.loads(self.cliente.call_args.args[0]["messages"][1]["content"])
        self.assertEqual(enviado["transcripcion"], [{"Psicólogo": "Hola"}, {"Paciente": "Buenos días"}])
        self.assertEqual(entrada, [{"Persona1": "Hola"}, {"Persona2": "Buenos días"}])

    def test_solicita_llama31_json_estricto_y_roles_sin_orden_fijo(self):
        roles = {"Persona1": "supervisor", "Persona2": "paciente"}
        ContextoLlama(cliente=self.cliente, roles=roles).process(self.entrada)
        enviado = self.cliente.call_args.args[0]
        self.assertEqual(enviado["model"], "llama3.1:8b")
        self.assertFalse(enviado["stream"])
        self.assertFalse(enviado["format"]["additionalProperties"])
        self.assertEqual(set(enviado["format"]["required"]), set(CAMPOS))
        self.assertEqual(json.loads(enviado["messages"][1]["content"])["rolesConocidos"],
                         {"Psicólogo": "supervisor", "Paciente": "paciente"})

    def test_acepta_etiquetas_clinicas_directamente(self):
        entrada = [{"Psicólogo": "¿Cómo estás?"}, {"Paciente": "Mejor."}]
        self.filtro.process(entrada)
        enviado = json.loads(self.cliente.call_args.args[0]["messages"][1]["content"])
        self.assertEqual(enviado["transcripcion"], entrada)

    def test_sin_diarizacion_agrega_el_contexto_de_dos_hablantes_al_prompt(self):
        entrada = [{"Sin identificar": "No quiero vivir mas"},
                   {"Sin identificar": "¿Desde cuando te sientes asi?"}]
        self.filtro.process(entrada, sinDiarizacion=True)
        mensajeSistema = self.cliente.call_args.args[0]["messages"][0]["content"]
        self.assertIn("dos personas", mensajeSistema)
        self.assertIn("contexto", mensajeSistema)
        # La transcripcion pasa completa y sin mapeo de roles conocido.
        enviado = json.loads(self.cliente.call_args.args[0]["messages"][1]["content"])
        self.assertEqual(enviado["transcripcion"], entrada)
        self.assertEqual(enviado["rolesConocidos"], {})

    def test_con_diarizacion_el_prompt_no_incluye_el_fallback(self):
        self.filtro.process(self.entrada)
        mensajeSistema = self.cliente.call_args.args[0]["messages"][0]["content"]
        self.assertNotIn("sin etiquetas de hablante", mensajeSistema)

    def test_mapa_explicito_puede_invertir_la_convencion(self):
        filtro = ContextoLlama(cliente=self.cliente,
                              roles={"Persona1": "paciente", "Persona2": "supervisor"})
        filtro.process([{"Persona1": "Mejor."}, {"Persona2": "¿Cómo estás?"}])
        enviado = json.loads(self.cliente.call_args.args[0]["messages"][1]["content"])
        self.assertEqual(enviado["transcripcion"], [{"Paciente": "Mejor."}, {"Psicólogo": "¿Cómo estás?"}])

    def test_roles_desconocidos_exigen_revision(self):
        resultado = salida()
        resultado["rolesIdentificados"] = False
        self.cliente.return_value = respuesta(resultado)
        self.assertTrue(self.filtro.process(self.entrada)["requiereRevision"])

    def test_resumen_inconsistente_no_oculta_indicadores(self):
        self.cliente.return_value = respuesta(salida(deseoPasivoMuerte=True))
        resultado = self.filtro.process(self.entrada)
        self.assertTrue(resultado["temaSuicida"])
        self.assertTrue(resultado["requiereRevision"])

    def test_entrada_invalida_no_consulta_ollama(self):
        for entrada in (None, "texto", [], [{}], [12], [{"P": ""}], [{"P": 1}],
                        [{"P": "a", "S": "b"}], [{"P": "x" * 12001}]):
            with self.subTest(entrada=str(entrada)[:50]):
                with self.assertRaises((ValueError, TypeError)):
                    self.filtro.process(entrada)
                self.assertIsNone(self.filtro.data)
        self.cliente.assert_not_called()

    def test_roles_invalidos_o_ajenos_al_fragmento(self):
        for roles in ([], {"P": "profesional"}, {"": "paciente"}):
            with self.subTest(roles=roles), self.assertRaises((ValueError, TypeError)):
                ContextoLlama(roles=roles)
        with self.assertRaises(ValueError):
            ContextoLlama(roles={"Persona3": "paciente"}, cliente=self.cliente).process(self.entrada)
        self.cliente.assert_not_called()

    def test_fallo_borra_resultado_anterior_sin_simular_negativo(self):
        self.filtro.process(self.entrada)
        for error in (URLError("sin conexión"), TimeoutError(), OSError(),
                      HTTPError("local", 404, "Not Found", {}, None), ValueError("JSON inválido")):
            self.cliente.side_effect = error
            with self.subTest(error=type(error).__name__), self.assertRaises(ErrorContextoLlama):
                self.filtro.process(self.entrada)
            self.assertIsNone(self.filtro.data)

    def test_no_acepta_texto_numeros_campos_extra_o_faltantes(self):
        for contenido in ("No puedo analizarlo", "```json\n{}\n```", "[]", "{}",
                          json.dumps({**salida(), "temaSuicida": "false"}),
                          json.dumps({**salida(), "esVD": 0}),
                          json.dumps({**salida(), "explicacion": "extra"}),
                          json.dumps(salida())[:-1] + ', "esVD": true}'):
            self.cliente.return_value = {"done": True, "message": {"content": contenido}}
            with self.subTest(contenido=contenido[:40]), self.assertRaises(ErrorContextoLlama):
                self.filtro.process(self.entrada)
            self.assertIsNone(self.filtro.data)

    def test_no_acepta_respuestas_incompletas(self):
        for incompleta in (None, {}, {"done": True}, {**respuesta(), "done": False},
                            {**respuesta(), "done_reason": "length"}):
            self.cliente.return_value = incompleta
            with self.subTest(respuesta=incompleta), self.assertRaises(ErrorContextoLlama):
                self.filtro.process(self.entrada)

    @patch("Dominio.Filtros.contextoLlama.urlopen")
    def test_transporte_http_local_con_utf8_y_timeout(self, abrir):
        abrir.return_value.__enter__.return_value.read.return_value = json.dumps(respuesta()).encode("utf-8")
        filtro = ContextoLlama(timeout=5)
        filtro.process(self.entrada)
        peticion = abrir.call_args.args[0]
        self.assertEqual(peticion.full_url, "http://127.0.0.1:11434/api/chat")
        self.assertEqual(peticion.method, "POST")
        self.assertEqual(abrir.call_args.kwargs["timeout"], 5)
        self.assertEqual(json.loads(peticion.data)["model"], "llama3.1:8b")

    def test_valida_url_local_y_timeout(self):
        for url in ("https://otro-servidor", "http://localhost:11434/api", "http://usuario@localhost"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                ContextoLlama(url=url)
        for timeout in (0, -1, float("inf"), float("nan")):
            with self.subTest(timeout=timeout), self.assertRaises(ValueError):
                ContextoLlama(timeout=timeout)


if __name__ == "__main__":
    unittest.main()
