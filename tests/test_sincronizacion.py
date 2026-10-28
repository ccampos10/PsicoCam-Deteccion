import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from Dominio.Filtros.sincronizacion import Sincronizacion


class SincronizacionTest(unittest.TestCase):
    def test_asigna_la_frase_al_hablante_activo(self):
        filtro = Sincronizacion()

        resultado = filtro.process(
            [{"12:00": "No quiero vivir mas"}],
            [{"12:00": "Persona1"}],
        )

        self.assertEqual(resultado, [{"Persona1": "No quiero vivir mas"}])
        self.assertEqual(filtro.data, resultado)

    def test_mantiene_hablante_hasta_la_siguiente_marca_y_ordena_entradas(self):
        filtro = Sincronizacion()

        resultado = filtro.process(
            [{18: "segunda frase"}, {12: "primera frase"}, {25: "tercera frase"}],
            [{20: "Persona2"}, {10: "Persona1"}],
        )

        self.assertEqual(
            resultado,
            [
                {"Persona1": "primera frase"},
                {"Persona1": "segunda frase"},
                {"Persona2": "tercera frase"},
            ],
        )

    def test_devuelve_lista_vacia_si_no_hay_datos_para_sincronizar(self):
        filtro = Sincronizacion()

        self.assertEqual(filtro.process([], [{12: "Persona1"}]), [])
        self.assertEqual(filtro.process([{12: "frase"}], []), [])

    def test_omite_frases_sin_marca_de_hablante_previa(self):
        filtro = Sincronizacion()

        self.assertEqual(
            filtro.process([{9: "frase sin hablante"}], [{10: "Persona1"}]),
            [],
        )


if __name__ == "__main__":
    unittest.main()
