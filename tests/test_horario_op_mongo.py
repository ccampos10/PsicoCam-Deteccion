import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))


class HorarioOpMongoTest(unittest.TestCase):
    def crear_adaptador(self, documento):
        from Adaptadores.HorarioOpMongo import HorarioOpMongo
        coleccion = MagicMock()
        coleccion.find_one.return_value = documento
        base = MagicMock()
        base.__getitem__.return_value = coleccion
        cliente = MagicMock()
        cliente.__getitem__.return_value = base
        return HorarioOpMongo(cliente=cliente), coleccion

    def test_consulta_horario_con_fechas_iso(self):
        adaptador, coleccion = self.crear_adaptador({"horaInicio": "2026-10-09T08:00:00", "horaTermino": "2026-10-09T22:00:00"})
        inicio, termino = adaptador.obtenerHorario()
        self.assertEqual(inicio, datetime(2026, 10, 9, 8))
        self.assertEqual(termino, datetime(2026, 10, 9, 22))
        coleccion.find_one.assert_called_once_with({})

    def test_consulta_acepta_datetime_bson(self):
        inicio = datetime(2026, 10, 9, 8, tzinfo=timezone.utc)
        termino = datetime(2026, 10, 9, 22, tzinfo=timezone.utc)
        adaptador, _ = self.crear_adaptador({"horaInicio": inicio, "horaTermino": termino})
        self.assertEqual(adaptador.obtenerHorario(), (inicio, termino))

    def test_falla_si_no_hay_documento(self):
        adaptador, _ = self.crear_adaptador(None)
        with self.assertRaises(LookupError):
            adaptador.obtenerHorario()

    def test_falla_si_falta_un_campo(self):
        adaptador, _ = self.crear_adaptador({"horaInicio": "2026-10-09T08:00:00"})
        with self.assertRaises(ValueError):
            adaptador.obtenerHorario()

    @patch.dict("os.environ", {}, clear=True)
    def test_exige_uri_al_crear_cliente_real(self):
        from Adaptadores.HorarioOpMongo import HorarioOpMongo
        with self.assertRaises(ValueError):
            HorarioOpMongo()
