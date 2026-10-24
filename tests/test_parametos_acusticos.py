import os
import sys
import unittest

import numpy as np
from scipy.signal import lfilter

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from Dominio.Filtros.parametrosAcusticos import ParametrosAcusticos, extraerParametrosAcusticos
from entidades.TramaAudiovisual import TramaAudiovisual

MUESTREO = 16000
VOCAL_A = ((700, 90), (1200, 110), (2600, 150))   # (frecuencia, ancho de banda) de F1, F2 y F3


def vocalSintetica(f0, formantes, segundos=3.0, jitter=0.004, semilla=0):
    """Voz sintética: tren de pulsos con F0 conocida filtrado por resonadores (formantes)."""
    rng = np.random.default_rng(semilla)
    n = int(segundos * MUESTREO)
    senal = np.zeros(n)
    t = 0.0
    while t < n:
        senal[int(t)] = 1.0
        t += MUESTREO / f0 * (1 + rng.normal(0, jitter))
    for frecuencia, ancho in formantes:
        r = np.exp(-np.pi * ancho / MUESTREO)
        theta = 2 * np.pi * frecuencia / MUESTREO
        senal = lfilter([1], [1, -2 * r * np.cos(theta), r * r], senal)
    senal = senal / np.max(np.abs(senal)) * 0.5
    return (senal + rng.normal(0, 0.002, n)).astype(np.float32)


def generarTramas(pcm: bytes, bytesPorTrama: int = MUESTREO // 10 * 2):
    """Simula el flujo de TramaAudiovisual (bloques de 100 ms) que entrega ObtenerAudio."""
    for i in range(0, len(pcm), bytesPorTrama):
        yield TramaAudiovisual(1, pcm[i:i + bytesPorTrama], muestreo=MUESTREO, canales=1)


class TestParametrosAcusticos(unittest.TestCase):

    def test_data_inicial_es_none(self):
        self.assertIsNone(ParametrosAcusticos().data)

    def test_extrae_f0_y_formantes_de_vocal_sintetica(self):
        r = extraerParametrosAcusticos(vocalSintetica(120, VOCAL_A), MUESTREO)
        self.assertAlmostEqual(r["f0Media"], 120, delta=2)
        self.assertAlmostEqual(r["f1"], 700, delta=100)
        self.assertAlmostEqual(r["f2"], 1200, delta=100)
        self.assertAlmostEqual(r["f3"], 2600, delta=150)
        self.assertIsNotNone(r["jitter"])

    def test_mas_jitter_en_la_senal_da_mayor_valor(self):
        poco = extraerParametrosAcusticos(vocalSintetica(120, VOCAL_A, jitter=0.002), MUESTREO)
        mucho = extraerParametrosAcusticos(vocalSintetica(120, VOCAL_A, jitter=0.02), MUESTREO)
        self.assertGreater(mucho["jitter"], poco["jitter"])

    def test_silencio_no_entrega_parametros(self):
        r = extraerParametrosAcusticos(np.zeros(MUESTREO * 3, dtype=np.float32), MUESTREO)
        self.assertEqual(r["tramasVoz"], 0)
        self.assertIsNone(r["f0Media"])
        self.assertIsNone(r["f1"])

    def test_process_lee_solo_la_ventana_del_generador_y_guarda_en_data(self):
        audio = vocalSintetica(120, VOCAL_A, segundos=8.0)
        pcm = (audio * 32767).astype("<i2").tobytes()
        tramas = generarTramas(pcm)
        filtro = ParametrosAcusticos(segundosVentana=5.0)

        resultado = filtro.process(tramas)

        self.assertIs(filtro.data, resultado)
        self.assertAlmostEqual(resultado["f0Media"], 120, delta=2)
        self.assertGreater(sum(1 for _ in tramas), 0)   # el resto del flujo queda sin consumir

    def test_process_sin_audio_deja_data_en_none(self):
        filtro = ParametrosAcusticos()
        self.assertIsNone(filtro.process(None))
        self.assertIsNone(filtro.process(iter([])))
        self.assertIsNone(filtro.process([TramaAudiovisual(1, None)]))
        self.assertIsNone(filtro.data)


if __name__ == "__main__":
    unittest.main()