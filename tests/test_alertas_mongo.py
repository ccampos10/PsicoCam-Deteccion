
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from Adaptadores.AlertasMongo import AlertasMongo


class AlertasMongoTest(unittest.TestCase):

    @patch.dict(
        os.environ,
        {
            "MONGODB_URI": "mongodb://servidor-prueba:27017",
            "MONGODB_DATABASE": "psicocam_prueba",
        },
        clear=True,
    )
    def test_utiliza_variables_entorno_estandarizadas(self):
        cliente = MagicMock()

        adaptador = AlertasMongo(cliente=cliente)

        self.assertEqual(adaptador.nombre_bd, "psicocam_prueba")
        self.assertEqual(adaptador.nombre_coleccion, "alertas")

        cliente.__getitem__.assert_called_with("psicocam_prueba")
        cliente.__getitem__.return_value.__getitem__.assert_called_with(
            "alertas"
        )

    @patch.dict(
        os.environ,
        {
            "MONGO_URI": "mongodb://servidor-antiguo:27017",
            "MONGO_DB_NAME": "base_antigua",
        },
        clear=True,
    )
    def test_no_utiliza_variables_antiguas(self):
        cliente = MagicMock()

        adaptador = AlertasMongo(cliente=cliente)

        self.assertEqual(adaptador.nombre_bd, "psicocam")
        self.assertEqual(adaptador.nombre_coleccion, "alertas")

    @patch.dict(
        os.environ,
        {
            "MONGODB_URI": "mongodb://servidor-prueba:27017",
            "MONGODB_DATABASE": "psicocam_prueba",
        },
        clear=True,
    )
    def test_permite_sobrescribir_base_de_datos(self):
        cliente = MagicMock()

        adaptador = AlertasMongo(
            cliente=cliente,
            nombreBase="otra_base",
        )

        self.assertEqual(adaptador.nombre_bd, "otra_base")
        self.assertEqual(adaptador.nombre_coleccion, "alertas")


if __name__ == "__main__":
    unittest.main()
