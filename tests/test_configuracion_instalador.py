import os
import unittest
from unittest.mock import patch

from main import cargarBoxesControlados


class ConfiguracionInstaladorTest(unittest.TestCase):
    def test_usa_espacio_espejo_y_cinco_boxes_por_defecto(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(cargarBoxesControlados(), [-1, 1, 2, 3, 4, 5])

    def test_lee_boxes_del_entorno_sin_duplicarlos(self):
        with patch.dict(os.environ, {"PSICOCAM_BOXES": "1, 3,3, 5"}, clear=True):
            self.assertEqual(cargarBoxesControlados(), [1, 3, 5])

    def test_admite_sala_espejo(self):
        self.assertEqual(cargarBoxesControlados("-1,1"), [-1, 1])

    def test_rechaza_valores_invalidos(self):
        with self.assertRaises(ValueError):
            cargarBoxesControlados("1,box2")


if __name__ == "__main__":
    unittest.main()

