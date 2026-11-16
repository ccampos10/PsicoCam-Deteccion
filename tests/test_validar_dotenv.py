import os
import unittest
from unittest.mock import patch

from main import main, validarDotEnv


class TestValidarDotEnv(unittest.TestCase):
    def setUp(self):
        self.entorno = {
            "MEDIAMTX_PATH": "mediamtx.exe",
            "MODELO_CLASIFICACION_RUTA": "modelo.joblib",
            "MEDIAMTX_HOST": "localhost",
            "MEDIAMTX_CANAL_BOX1": "box1",
            "API_CORREO": "servicio@example.com",
            "API_PASSWORD": "password",
            "API_URL": "http://localhost:3000",
            "SMTP_HOST": "smtp.example.com",
            "SMTP_USER": "servicio",
            "SMTP_PASSWORD": "password",
            "SMILE_USER": "usuario",
            "SMILE_PASSWORD": "password",
            "SMILE_URL_BASE": "https://example.com",
        }

    def validar(self, cambios=None):
        entorno = {**self.entorno, **(cambios or {})}
        with patch.dict(os.environ, entorno, clear=True), patch("os.path.isfile", return_value=True):
            validarDotEnv()

    def test_entorno_valido_y_opcionales_omitidas(self):
        with patch("builtins.print") as salida:
            self.validar()
        salida.assert_called_once_with("El entorno está correctamente configurado.")

    def test_sin_ruta_de_modelo(self):
        entorno = {nombre: valor for nombre, valor in self.entorno.items()
                if nombre != "MODELO_CLASIFICACION_RUTA"}
        with patch.dict(os.environ, entorno, clear=True), patch("os.path.isfile", return_value=True):
            validarDotEnv()
        self.validar({"MODELO_CLASIFICACION_RUTA": "", "CLASIFICACION_MODELO_RUTA": ""})

    def test_ruta_de_modelo_configurada_debe_existir(self):
        for nombre in ("MODELO_CLASIFICACION_RUTA", "CLASIFICACION_MODELO_RUTA"):
            entorno = {**self.entorno, "MODELO_CLASIFICACION_RUTA": "", nombre: "inexistente.joblib"}
            with self.subTest(nombre=nombre), patch.dict(os.environ, entorno, clear=True), \
                patch("os.path.isfile", side_effect=lambda ruta: ruta != "inexistente.joblib"):
                with self.assertRaisesRegex(ValueError, nombre):
                    validarDotEnv()

    def test_falta_credencial_y_no_expone_valores(self):
        with self.assertRaisesRegex(ValueError, "API_PASSWORD"):
            self.validar({"API_PASSWORD": ""})

    def test_valores_invalidos_identifican_variable(self):
        for nombre, valor in (
            ("MEDIAMTX_SRT_PUERTO", "65536"),
            ("MEDIAMTX_RECONEXION_JITTER", "nan"),
            ("MEDIAMTX_PROTOCOLO", "udp"),
            ("SMILE_TEST", "si"),
            ("SMILE_TEST", " true "),
            ("API_URL", "sin-url"),
            ("OBS_RED_ESCANEO", "10.0.0.0/8"),
            ("SMTP_PORT", ""),
            ("OLLAMA_TIMEOUT", ""),
        ):
            with self.subTest(nombre=nombre), self.assertRaisesRegex(ValueError, nombre):
                self.validar({nombre: valor})

    def test_relaciones_entre_valores(self):
        for cambios, nombre in (
            ({"MEDIAMTX_USUARIO": "usuario"}, "MEDIAMTX_CLAVE"),
            ({"AUDIO_VENTANA_MIN_SEGUNDOS": "7"}, "AUDIO_VENTANA_MIN_SEGUNDOS"),
            ({"MEDIAMTX_RECONEXION_DELAY_MAXIMO": "1"}, "MEDIAMTX_RECONEXION_DELAY_MAXIMO"),
        ):
            with self.subTest(cambios=cambios), self.assertRaisesRegex(ValueError, nombre):
                self.validar(cambios)

    def test_smile_test_y_host_por_box(self):
        self.validar({
            "SMILE_TEST": "true", "SMILE_USER": "", "SMILE_PASSWORD": "",
            "SMILE_URL_BASE": "", "MEDIAMTX_HOST": "", "MEDIAMTX_HOST_BOX1": "localhost",
        })

    def test_sala_espejo_habilitada(self):
        self.validar({
            "PSICOCAM_BOXES": "-1", "MEDIAMTX_HOST": "",
            "MEDIAMTX_HOST_SALA_ESPEJO": "localhost",
            "MEDIAMTX_CANAL_SALA_ESPEJO": "espejo",
        })

    def test_box_configurado_no_habilitado_no_cuenta(self):
        with self.assertRaisesRegex(ValueError, "MEDIAMTX_CANAL"):
            self.validar({"PSICOCAM_BOXES": "2"})

    def test_puerto_de_sala_espejo_invalido(self):
        with self.assertRaisesRegex(ValueError, "MEDIAMTX_PUERTO_SALA_ESPEJO"):
            self.validar({"PSICOCAM_BOXES": "-1", "MEDIAMTX_PUERTO_SALA_ESPEJO": "0"})

    def test_proxy_necesita_clave_privada(self):
        with self.assertRaisesRegex(ValueError, "SMILE_CLAVE_PRIVADA"):
            self.validar({"SMILE_USE_PROXY": "true"})

    def test_archivo_inexistente_identifica_variable(self):
        with patch.dict(os.environ, self.entorno, clear=True), patch("os.path.isfile", return_value=False):
            with self.assertRaisesRegex(ValueError, "MEDIAMTX_PATH"):
                validarDotEnv()

    def test_ffmpeg_configurado_debe_existir(self):
        entorno = {**self.entorno, "MEDIAMTX_FFMPEG_PATH": "ffmpeg-inexistente"}
        with patch.dict(os.environ, entorno, clear=True), \
            patch("os.path.isfile", side_effect=lambda ruta: ruta != "ffmpeg-inexistente"), \
            patch("shutil.which", return_value=None):
            with self.assertRaisesRegex(ValueError, "MEDIAMTX_FFMPEG_PATH"):
                validarDotEnv()

    def test_main_no_inicia_si_la_validacion_falla(self):
        with patch("main.load_dotenv"), patch("main.validarDotEnv", side_effect=ValueError("API_URL")), \
            patch("main.Orquestador") as orquestador, patch("main.Debug.info") as registrar_error:
            resultado = main()
        self.assertEqual(resultado, 1)
        orquestador.assert_not_called()
        registrar_error.assert_called_once()
        self.assertIn("API_URL", registrar_error.call_args.args[1])


if __name__ == "__main__":
    unittest.main()
