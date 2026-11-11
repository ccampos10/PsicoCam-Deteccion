import os

from pymongo import MongoClient

from src.Interfaces.IRegistroAlertas import IRegistroAlertas
from src.entidades.Alerta import Alerta, NivelAlerta

# SCRUM-589: mapeo inverso al usado por el Backend para mostrar el nivel
# (PsicoCam-Backend/src/services/alertaService.js: MAPA_NIVEL Rojo->Alto,
# Amarillo->Medio, Verde->Bajo). Mongo guarda el semaforo; la entidad usa
# el nivel clinico.
MAPA_NIVEL_A_MONGO = {
    NivelAlerta.ALTO: "Rojo",
    NivelAlerta.MEDIO: "Amarillo",
    NivelAlerta.BAJO: "Verde",
}


class AlertasMongo(IRegistroAlertas):
    """Adaptador MongoDB de IRegistroAlertas (SCRUM-589).

    Estandarizado según la convención de BitacoraMongo y HorarioOpMongo.
    """

    def __init__(self, cliente=None, uri=None, nombreBase=None, nombreColeccion=None):
        self.__uri = uri or os.getenv("MONGODB_URI")
        self.__nombreBase = nombreBase or os.getenv("MONGODB_DATABASE", "psicocam")
        self.__nombreColeccion = nombreColeccion or os.getenv(
            "MONGODB_ALERTAS_COLLECTION", "alertas"
        )
        self.__cliente = cliente or self.__crearCliente()
        self.__coleccion = self.__cliente[self.__nombreBase][self.__nombreColeccion]

    @property
    def nombreBase(self):
        return self.__nombreBase

    @property
    def nombre_bd(self):
        return self.__nombreBase

    @property
    def nombreColeccion(self):
        return self.__nombreColeccion

    @property
    def nombre_coleccion(self):
        return self.__nombreColeccion

    def registrar(self, alerta: Alerta):
        """Guarda la alerta en la coleccion de alertas con el formato requerido."""
        documento = self.__documento_desde_alerta(alerta)
        resultado = self.__coleccion.insert_one(documento)
        return str(resultado.inserted_id)

    # Cierra la conexion cuando el adaptador deja de utilizarse.
    def cerrar(self):
        if hasattr(self.__cliente, "close"):
            self.__cliente.close()

    def __crearCliente(self):
        if not self.__uri:
            raise ValueError("Falta configurar MONGODB_URI en el entorno.")
        return MongoClient(self.__uri)

    @staticmethod
    def __documento_desde_alerta(alerta: Alerta) -> dict:
        fecha = alerta.fecha
        fecha_hora_gen = fecha.isoformat() if hasattr(fecha, "isoformat") else str(fecha)
        fragmento = alerta.fragmentoConversacion or ""
        return {
            "numero_BOX": alerta.nBox,
            "tipo_alerta": alerta.categoria.value,
            "nivel_urgencia": MAPA_NIVEL_A_MONGO[alerta.nivel],
            "fecha_hora_gen": fecha_hora_gen,
            "clasificacion": "",
            "correo_destino": alerta.supervisor,
            "fecha_hora_clas": "",
            "evaluado_por": "",
            "conversacion": (
                [{"persona": "desconocido", "frase": fragmento, "detectado": True}]
                if fragmento else []
            ),
        }