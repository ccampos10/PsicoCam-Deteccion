import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from Dominio.Filtros.sincronizacion import Sincronizacion
from entidades.SegmentoTranscripcion import SegmentoTranscripcion


def segmento(texto, inicio, fin, base=0.0):
    # Crea un SegmentoTranscripcion con marca de tiempo base opcional.
    return SegmentoTranscripcion(
        texto=texto, inicio=inicio, fin=fin, tiempoBaseMonotono=base,
    )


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

    def test_acepta_segmentos_de_transcripcion_y_usa_tiempo_absoluto(self):
        filtro = Sincronizacion()
        frases = [
            segmento("Hola, ¿como te sientes?", 1.0, 3.0, base=100.0),
            segmento("Hoy me siento mejor", 4.0, 6.0, base=100.0),
        ]

        resultado = filtro.process(frases, [{101.0: "Persona1"}, {104.0: "Persona2"}])

        self.assertEqual(
            resultado,
            [
                {"Persona1": "Hola, ¿como te sientes?"},
                {"Persona2": "Hoy me siento mejor"},
            ],
        )
        # El hablante queda guardado en cada segmento para uso posterior.
        self.assertEqual(frases[0].hablante, "Persona1")
        self.assertEqual(frases[1].hablante, "Persona2")

    def test_frase_que_cruza_un_cambio_de_hablante_va_al_que_mas_solapa(self):
        frase = segmento("No puedo vivir asi", 3.5, 6.0, base=100.0)

        resultado = Sincronizacion().process(
            [frase],
            [{101.0: "Persona1"}, {104.0: "Persona2"}],
        )

        # 0.5s de Persona1 contra 2.0s de Persona2.
        self.assertEqual(resultado, [{"Persona2": "No puedo vivir asi"}])

    def test_ordena_los_fragmentos_por_tiempo(self):
        frases = [
            segmento("segunda frase", 5.0, 6.0),
            segmento("primera frase", 1.0, 2.0),
        ]

        resultado = Sincronizacion().process(frases, [{0.0: "Persona1"}])

        self.assertEqual(
            resultado,
            [{"Persona1": "primera frase"}, {"Persona1": "segunda frase"}],
        )

    def test_omite_segmentos_anteriores_a_la_primera_marca(self):
        frase = segmento("frase muy temprana", 0.0, 1.0)

        self.assertEqual(Sincronizacion().process([frase], [{10.0: "Persona1"}]), [])


if __name__ == "__main__":
    unittest.main()
