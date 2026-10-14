import os

from Interfaces.IRegistroAlertas import IRegistroAlertas
from entidades.Alerta import Alerta, NivelAlerta

# SCRUM-589: mapeo inverso al usado por el Backend para mostrar el nivel
# (PsicoCam-Backend/src/services/alertaService.js: MAPA_NIVEL Rojo->Alto,
# Amarillo->Medio, Verde->Bajo). Mongo guarda el semaforo; la entidad usa
# el nivel clinico.
MAPA_NIVEL_A_MONGO = {
    NivelAlerta.ALTO: "Rojo",
    NivelAlerta.MEDIO: "Amarillo",
    NivelAlerta.BAJO: "Verde",
}

URI_POR_DEFECTO = "mongodb://127.0.0.1:27017"
BD_POR_DEFECTO = "psicocam"
COLECCION_ALERTAS = "alertas"


class AlertasMongo(IRegistroAlertas):
    """Adaptador MongoDB de IRegistroAlertas (SCRUM-589).

    SCRUM-591: implementa ``registrar(alerta)`` de IRegistroAlertas.
    SCRUM-592: se conecta al documento (coleccion) ``alertas``.
    SCRUM-593: URI y base de datos configurables via .env
        (MONGO_URI, MONGO_DB_NAME). Por compatibilidad tambien se acepta
        MONGODB_URI (usado en otras secciones del .env.example); la
        precedencia es: parametro > MONGO_URI > MONGODB_URI > localhost.
    """

    def __init__(self, uri=None, nombre_bd=None, nombre_coleccion=COLECCION_ALERTAS,
                 cliente=None):
        import warnings
        self.__uri = uri or os.getenv("MONGO_URI", None) or os.getenv("MONGODB_URI", URI_POR_DEFECTO)
        if self.__uri == URI_POR_DEFECTO:
            warnings.warn(
                "AlertasMongo: ni MONGO_URI ni MONGODB_URI estan definidas; "
                f"se usa {URI_POR_DEFECTO} por defecto.",
                UserWarning,
            )
        self.__nombre_bd = (
            nombre_bd
            or os.getenv("MONGO_DB_NAME", None)
            or os.getenv("MONGODB_DATABASE", BD_POR_DEFECTO)
        )
        self.__nombre_coleccion = nombre_coleccion or COLECCION_ALERTAS
        if cliente is not None:
            self.__cliente = cliente
        else:
            from pymongo import MongoClient
            self.__cliente = MongoClient(self.__uri, serverSelectionTimeoutMS=5000)
        self.__coleccion = self.__cliente[self.__nombre_bd][self.__nombre_coleccion]

    @property
    def nombre_bd(self):
        return self.__nombre_bd

    @property
    def nombre_coleccion(self):
        return self.__nombre_coleccion

    def registrar(self, alerta: Alerta):
        """Guarda la alerta en ``alertas`` con todos los datos del diagrama."""
        documento = self.__documento_desde_alerta(alerta)
        resultado = self.__coleccion.insert_one(documento)
        return str(resultado.inserted_id)

    def cerrar(self):
        try:
            self.__cliente.close()
        except Exception:
            pass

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
            "conversacion": (
                [{"persona": "desconocido", "frase": fragmento, "detectado": True}]
                if fragmento else []
            ),
        }
