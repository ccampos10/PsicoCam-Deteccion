"""Filtro de clasificación de alertas (SCRUM-413).

Entrada (un solo diccionario)::

    {
        "clasificacionLLM": {...},   # salida de ContextoLlama.data
        "parametros": {...},         # salida de ParametrosAcusticos.data
        "supervisor": "correo@...",  # opcional si se pasó al constructor
        "nBox": 1,                   # opcional si se pasó al constructor
        "fragmentoConversacion": "...",  # opcional; si falta se busca en clasificacionLLM
    }

Salida: una instancia de ``Alerta`` o ``None`` si no existe alerta. El resultado
queda guardado en ``data``.

Sigue el diagrama ``diagrama_clasificacion_alertas_mermaid.txt``:

1. Si ``clasificacionLLM["esVD"]`` es verdadero -> alerta roja (ALTO, VD).
2. Si ``clasificacionLLM["estaPlanificado"]`` es verdadero -> alerta roja (ALTO, RS).
3. En cualquier otro caso, el modelo de clasificación predice el nivel de alerta.

El modelo debe exponer ``predict([vector])`` y devolver ``None``/``"sin_alerta"``
o un nivel (``"Bajo"``, ``"Medio"``, ``"Alto"``, ``NivelAlerta``, 1/2/3).
También puede devolver ``{"nivel": ..., "categoria": ...}``. El vector de
características respeta el orden de ``CARACTERISTICAS``.

Si no se inyecta un modelo ni se configura ``MODELO_CLASIFICACION_RUTA``, se
entrena un ``RandomForestClassifier`` de ejemplo con datos sintéticos que
codifican el diagrama y RF-05. Para producción se debe inyectar el modelo
preentrenado real o cargarlo desde la variable de entorno con ``joblib``.
"""

import math
import os
from datetime import datetime
from numbers import Real

from Dominio.Filtros.filtro import Filtro
from entidades.Alerta import Alerta, CategoriaAlerta, NivelAlerta

# Orden estable del vector que recibe el modelo. Si se entrena un modelo nuevo,
# debe usar exactamente este orden.
CAMPOS_ACUSTICOS = ("f0Media", "f0Desviacion", "jitter", "f1", "f2", "f3", "tramasVoz")
CAMPOS_LLM = (
    "esVD",
    "temaSuicida",
    "ideacionActiva",
    "deseoPasivoMuerte",
    "consideraMetodo",
    "hayIntencion",
    "estaPlanificado",
    "conductaPreparatoria",
    "conductaSuicida",
    "antecedentesSuicidas",
    "requiereRevision",
)
CARACTERISTICAS = CAMPOS_ACUSTICOS + CAMPOS_LLM

_SIN_ALERTA = {"", "none", "null", "sin_alerta", "sin alerta", "ninguna", "no", "false", "0", "-1"}


class ErrorClasificacion(RuntimeError):
    """El modelo no está disponible o devolvió una salida que no se puede interpretar."""


_MODELO_RF_POR_DEFECTO = None


def _entrenarRandomForestPorDefecto():
    """Entrena un RandomForest de ejemplo si no hay modelo preentrenado.

    El dataset sintético cubre las combinaciones de VD, planificación, señal
    verbal, señal acústica y revisión pendiente. No es un modelo clínico: es un
    reemplazo reproducible para que el filtro use Random Forest desde el primer
    arranque. En producción se debe configurar ``MODELO_CLASIFICACION_RUTA``.
    """
    global _MODELO_RF_POR_DEFECTO
    if _MODELO_RF_POR_DEFECTO is not None:
        return _MODELO_RF_POR_DEFECTO

    from sklearn.ensemble import RandomForestClassifier

    def fila(es_vd, planificado, verbal, acustico, revision):
        valores = {campo: 0.0 for campo in CARACTERISTICAS}
        valores.update({
            "f0Media": 120.0,
            "f0Desviacion": 45.0 if acustico else 10.0,
            "jitter": 0.05 if acustico else 0.005,
            "f1": 700.0,
            "f2": 1200.0,
            "f3": 2600.0,
            "tramasVoz": 100.0,
            "esVD": float(es_vd),
            # temaSuicida resume los indicadores actuales del LLM
            # (contextoLlama.py); por eso el modelo de ejemplo se apoya en él.
            "temaSuicida": float(verbal),
            "ideacionActiva": float(verbal),
            "estaPlanificado": float(planificado),
            "requiereRevision": float(revision),
        })
        return [valores[campo] for campo in CARACTERISTICAS]

    X, y = [], []
    for es_vd in (False, True):
        for planificado in (False, True):
            for verbal in (False, True):
                for acustico in (False, True):
                    for revision in (False, True):
                        X.append(fila(es_vd, planificado, verbal, acustico, revision))
                        if es_vd or planificado or (verbal and acustico):
                            y.append("Alto")
                        elif verbal:
                            y.append("Medio")
                        elif acustico and revision:
                            y.append("Bajo")
                        else:
                            y.append("sin_alerta")

    modelo = RandomForestClassifier(n_estimators=100, random_state=42)
    modelo.fit(X, y)
    _MODELO_RF_POR_DEFECTO = modelo
    return modelo


class Clasificacion(Filtro):
    """Clasifica la alerta a partir del contexto verbal y los parámetros acústicos.

    ``process`` recibe un único diccionario con ``clasificacionLLM`` y
    ``parametros``. ``supervisor`` y ``nBox`` pueden venir en ese diccionario o
    pasarse al constructor (útil cuando el pipeline ya los conoce).
    """

    def __init__(self, modelo=None, rutaModelo=None, supervisor=None, nBox=None):
        self.__data = None
        self.__supervisor = supervisor
        self.__nBox = nBox
        if modelo is not None and not callable(getattr(modelo, "predict", None)):
            raise TypeError("El modelo debe exponer un método predict(X).")
        self.__modelo = modelo if modelo is not None else self.__cargarModelo(rutaModelo)

    @property
    def data(self):
        """Última ``Alerta`` generada, o ``None`` si no hubo alerta."""
        return self.__data

    @property
    def modelo(self):
        """Modelo de clasificación cargado o entrenado por el filtro."""
        return self.__modelo

    def process(self, data):
        self.__data = None
        llm, parametros, supervisor, nBox, fragmento = self.__validarEntrada(data)

        # Diagrama: primero VD, luego planificación suicida. Ambas son rojas.
        if llm.get("esVD") is True:
            self.__data = self.__crearAlerta(
                NivelAlerta.ALTO, CategoriaAlerta.VD, supervisor, nBox, fragmento
            )
            return self.__data
        if llm.get("estaPlanificado") is True:
            self.__data = self.__crearAlerta(
                NivelAlerta.ALTO, CategoriaAlerta.RS, supervisor, nBox, fragmento
            )
            return self.__data

        nivel, categoria = self.__predecir(llm, parametros)
        if nivel is None:
            return None

        if categoria is None:
            categoria = CategoriaAlerta.VD if llm.get("esVD") is True else CategoriaAlerta.RS
        self.__data = self.__crearAlerta(nivel, categoria, supervisor, nBox, fragmento)
        return self.__data

    # -- carga y predicción ------------------------------------------------

    def __cargarModelo(self, rutaModelo):
        ruta = (
            rutaModelo
            or os.getenv("MODELO_CLASIFICACION_RUTA")
            or os.getenv("CLASIFICACION_MODELO_RUTA")
        )
        if not ruta:
            return _entrenarRandomForestPorDefecto()

        try:
            import joblib
        except ImportError as error:
            raise ErrorClasificacion(
                "joblib no está instalado; no se puede cargar el modelo de clasificación."
            ) from error

        try:
            modelo = joblib.load(ruta)
        except Exception as error:
            raise ErrorClasificacion(
                f"No se pudo cargar el modelo de clasificación desde '{ruta}'."
            ) from error

        if not callable(getattr(modelo, "predict", None)):
            raise ErrorClasificacion("El archivo cargado no expone un método predict(X).")
        return modelo

    def __predecir(self, llm, parametros):
        vector = [self.__aNumero(parametros.get(campo)) for campo in CAMPOS_ACUSTICOS]
        vector += [self.__aNumero(llm.get(campo)) for campo in CAMPOS_LLM]
        try:
            salida = self.__modelo.predict([vector])
        except Exception as error:
            raise ErrorClasificacion("El modelo de clasificación no pudo predecir.") from error
        return self.__interpretarSalida(salida)

    def __interpretarSalida(self, salida):
        salida = self.__desempaquetar(salida)
        if isinstance(salida, dict):
            nivel_valor = salida.get("nivel", salida.get("nivelAlerta"))
            categoria_valor = salida.get("categoria", salida.get("categoriaAlerta"))
        elif isinstance(salida, (list, tuple)) and len(salida) == 2:
            nivel_valor, categoria_valor = salida
        else:
            nivel_valor, categoria_valor = salida, None

        return self.__nivelDesdeValor(nivel_valor), self.__categoriaDesdeValor(categoria_valor)

    @staticmethod
    def __desempaquetar(salida):
        if hasattr(salida, "tolist"):
            salida = salida.tolist()
        if isinstance(salida, (list, tuple)):
            if len(salida) == 1:
                return salida[0]
            if len(salida) == 2:
                # Forma (nivel, categoria) devuelta directamente por el modelo.
                return salida
            raise ErrorClasificacion("El modelo debe devolver una predicción por entrada.")
        return salida

    @staticmethod
    def __nivelDesdeValor(valor):
        if valor is None:
            return None
        if isinstance(valor, NivelAlerta):
            return valor
        if isinstance(valor, bool):
            return NivelAlerta.MEDIO if valor else None
        if isinstance(valor, Real):
            numero = float(valor)
            if not math.isfinite(numero) or numero == 0:
                return None
            mapa = {1: NivelAlerta.BAJO, 2: NivelAlerta.MEDIO, 3: NivelAlerta.ALTO}
            if numero.is_integer() and int(numero) in mapa:
                return mapa[int(numero)]
            raise ErrorClasificacion(f"Nivel de alerta numérico no reconocido: {valor!r}.")

        texto = str(valor).strip().lower()
        if texto in _SIN_ALERTA:
            return None
        mapa = {
            "bajo": NivelAlerta.BAJO, "baja": NivelAlerta.BAJO,
            "verde": NivelAlerta.BAJO, "low": NivelAlerta.BAJO, "1": NivelAlerta.BAJO,
            "medio": NivelAlerta.MEDIO, "media": NivelAlerta.MEDIO,
            "amarillo": NivelAlerta.MEDIO, "amarilla": NivelAlerta.MEDIO,
            "medium": NivelAlerta.MEDIO, "2": NivelAlerta.MEDIO,
            "alto": NivelAlerta.ALTO, "alta": NivelAlerta.ALTO,
            "rojo": NivelAlerta.ALTO, "roja": NivelAlerta.ALTO,
            "high": NivelAlerta.ALTO, "3": NivelAlerta.ALTO,
        }
        if texto in mapa:
            return mapa[texto]
        raise ErrorClasificacion(f"Nivel de alerta no reconocido: {valor!r}.")

    @staticmethod
    def __categoriaDesdeValor(valor):
        if valor is None:
            return None
        if isinstance(valor, CategoriaAlerta):
            return valor
        texto = str(valor).strip().lower()
        if "vd" in texto or "vulner" in texto:
            return CategoriaAlerta.VD
        if "rs" in texto or "suicid" in texto or "riesgo" in texto:
            return CategoriaAlerta.RS
        raise ErrorClasificacion(f"Categoría de alerta no reconocida: {valor!r}.")

    # -- validación y utilidades ------------------------------------------

    def __validarEntrada(self, data):
        if not isinstance(data, dict):
            raise TypeError("La entrada debe ser un diccionario con clasificacionLLM y parametros.")

        llm = data.get("clasificacionLLM")
        parametros = data.get("parametros")
        if not isinstance(llm, dict):
            raise ValueError("clasificacionLLM debe ser un diccionario.")
        if not isinstance(parametros, dict):
            raise ValueError("parametros debe ser un diccionario.")

        supervisor = data.get("supervisor", self.__supervisor)
        nBox = data.get("nBox", self.__nBox)
        if isinstance(nBox, str) and nBox.strip().isdigit():
            nBox = int(nBox)
        if not isinstance(supervisor, str) or not supervisor.strip():
            raise ValueError("Falta el supervisor (correo) de la alerta.")
        if isinstance(nBox, bool) or not isinstance(nBox, int):
            raise ValueError("Falta nBox o no es un entero.")

        fragmento = data.get("fragmentoConversacion")
        if fragmento is None:
            for clave in ("fragmentoConversacion", "fragmentoDeInteres", "fragmento"):
                if isinstance(llm.get(clave), str):
                    fragmento = llm[clave]
                    break
        if fragmento is None:
            fragmento = ""
        if not isinstance(fragmento, str):
            raise ValueError("fragmentoConversacion debe ser texto.")

        return llm, parametros, supervisor.strip(), nBox, fragmento

    @staticmethod
    def __aNumero(valor):
        if isinstance(valor, bool):
            return 1.0 if valor else 0.0
        if isinstance(valor, Real):
            numero = float(valor)
            return numero if math.isfinite(numero) else 0.0
        return 0.0

    @staticmethod
    def __crearAlerta(nivel, categoria, supervisor, nBox, fragmento):
        return Alerta(datetime.now(), nBox, categoria, nivel, supervisor, fragmento)
