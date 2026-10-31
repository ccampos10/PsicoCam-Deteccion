import sys
from pathlib import Path
import unittest
from unittest.mock import MagicMock
from datetime import datetime

# Agregar la carpeta 'src' al path de busqueda de modulos
ruta_src = Path(__file__).resolve().parent.parent / "src"
if str(ruta_src) not in sys.path:
    sys.path.insert(0, str(ruta_src))

from Dominio.Filtros.FiltroNotificacion import FiltroNotificacion
from Interfaces.INotificacion import INotificacion
from entidades.Alerta import Alerta, CategoriaAlerta, NivelAlerta


class TestFiltroNotificacion(unittest.TestCase):

    def setUp(self):
        self.alerta_ejemplo = Alerta(
            fecha=datetime.now(),
            nBox=1,
            categoria=CategoriaAlerta.RS,
            nivel=NivelAlerta.ALTO,
            supervisor="supervisor@psicocam.cl",
            fragmentoConversacion="Frase de riesgo detectada"
        )
        self.mock_notificador = MagicMock(spec=INotificacion)

    def test_envia_notificacion_cuando_hay_alerta(self):
        filtro = FiltroNotificacion(notificador=self.mock_notificador)
        
        filtro.process(self.alerta_ejemplo)

        self.mock_notificador.send.assert_called_once_with(self.alerta_ejemplo)
        self.assertEqual(filtro.data, self.alerta_ejemplo)

    def test_no_envia_cuando_data_es_none(self):
        filtro = FiltroNotificacion(notificador=self.mock_notificador)

        filtro.process(None)

        self.mock_notificador.send.assert_not_called()
        self.assertIsNone(filtro.data)

    def test_sin_notificador_no_falla(self):
        filtro = FiltroNotificacion(notificador=None)

        filtro.process(self.alerta_ejemplo)

        self.assertEqual(filtro.data, self.alerta_ejemplo)


if __name__ == "__main__":
    unittest.main()