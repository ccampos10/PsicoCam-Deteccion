import sys
import unittest
from datetime import datetime
from unittest.mock import MagicMock, patch

sys.path.insert(0, "src")

from Adaptadores.BitacoraMongo import BitacoraMongo
from entidades.SystemInfo import NivelError, SystemInfo


class BitacoraMongoTest(unittest.TestCase):
    def crear_adaptador(self):
        cliente = MagicMock()
        coleccion = MagicMock()
        cliente["psicocam"]["bitacora"] = coleccion
        cliente.__getitem__.return_value.__getitem__.return_value = coleccion
        resultado = MagicMock()
        resultado.inserted_id = "id-prueba"
        coleccion.insert_one.return_value = resultado
        return BitacoraMongo(cliente=cliente), coleccion

    def test_registra_documento_con_formato_de_diagrama(self):
        adaptador, coleccion = self.crear_adaptador()
        evento = SystemInfo("Transmision iniciada", NivelError.INFORMACION, datetime(2026, 10, 9, 8, 30))

        identificador = adaptador.registrar(evento, usuario="admin", accion="iniciar_transmision")

        self.assertEqual(identificador, "id-prueba")
        documento = coleccion.insert_one.call_args.args[0]
        self.assertEqual(documento["fecha_hora"], "2026-10-09T08:30:00")
        self.assertEqual(documento["usuario"], "admin")
        self.assertEqual(documento["clasificacion"], NivelError.INFORMACION.value)
        self.assertEqual(documento["accion"], "iniciar_transmision")
        self.assertEqual(documento["detalle"], "Transmision iniciada")
        self.assertIsNone(documento["alerta"])

    def test_convierte_alerta_a_object_id(self):
        adaptador, coleccion = self.crear_adaptador()
        evento = SystemInfo("Alerta generada", NivelError.GRAVE, datetime.now())

        adaptador.registrar(evento, alerta="507f1f77bcf86cd799439011")

        self.assertEqual(str(coleccion.insert_one.call_args.args[0]["alerta"]), "507f1f77bcf86cd799439011")

    @patch.dict("os.environ", {}, clear=True)
    def test_exige_uri_si_no_se_inyecta_cliente(self):
        with self.assertRaises(ValueError):
            BitacoraMongo(uri=None)

if __name__ == "__main__":
    unittest.main()
