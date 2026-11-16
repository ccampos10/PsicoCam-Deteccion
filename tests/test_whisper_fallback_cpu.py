import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

from src.Adaptadores.FasterWhisperAdaptador import FasterWhisperAdaptador
from src.Adaptadores.WhisperAdaptador import WhisperAdaptador


class WhisperFallbackCpuTest(unittest.TestCase):
    def test_faster_whisper_reintenta_en_cpu_si_cuda_falla(self):
        modelo_cpu = object()
        cargar_modelo = Mock(side_effect=[RuntimeError("CUDA no disponible"), modelo_cpu])
        modulo = types.ModuleType("faster_whisper")
        modulo.WhisperModel = cargar_modelo

        with tempfile.TemporaryDirectory() as directorio:
            adaptador = FasterWhisperAdaptador(
                nombreModelo="modelo-test",
                dispositivo="cuda",
                rutaDescargaModelo=directorio,
            )
            with patch.dict(
                FasterWhisperAdaptador._FasterWhisperAdaptador__modelosCache,
                {},
                clear=True,
            ), patch.dict(sys.modules, {"faster_whisper": modulo}):
                modelo = adaptador._FasterWhisperAdaptador__obtenerModelo()

        self.assertIs(modelo, modelo_cpu)
        self.assertEqual(
            [llamada.kwargs["device"] for llamada in cargar_modelo.call_args_list],
            ["cuda", "cpu"],
        )
        self.assertEqual(cargar_modelo.call_args_list[-1].kwargs["compute_type"], "int8")

    def test_whisper_reintenta_en_cpu_si_cuda_falla(self):
        modelo_cpu = object()
        cargar_modelo = Mock(side_effect=[RuntimeError("CUDA no disponible"), modelo_cpu])
        modulo_whisper = types.ModuleType("whisper")
        modulo_whisper.load_model = cargar_modelo
        modulo_torch = types.ModuleType("torch")
        modulo_torch.backends = types.SimpleNamespace(
            cuda=types.SimpleNamespace(matmul=types.SimpleNamespace(allow_tf32=False)),
            cudnn=types.SimpleNamespace(allow_tf32=False, benchmark=False),
        )

        with tempfile.TemporaryDirectory() as directorio:
            adaptador = WhisperAdaptador(
                nombreModelo="modelo-test",
                dispositivo="cuda",
                rutaDescargaModelo=directorio,
            )
            with patch.dict(
                WhisperAdaptador._WhisperAdaptador__modelosCache,
                {},
                clear=True,
            ), patch.dict(
                sys.modules,
                {"torch": modulo_torch, "whisper": modulo_whisper},
            ):
                modelo = adaptador._WhisperAdaptador__obtenerModelo()

        self.assertIs(modelo, modelo_cpu)
        self.assertEqual(
            [llamada.kwargs["device"] for llamada in cargar_modelo.call_args_list],
            ["cuda", "cpu"],
        )


if __name__ == "__main__":
    unittest.main()
