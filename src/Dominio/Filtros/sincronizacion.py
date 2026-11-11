# Filtro que asigna cada frase transcrita a un hablante (SCRUM-790).


from bisect import bisect_right
from numbers import Real

from .filtro import Filtro


class Sincronizacion(Filtro):
    # Sincroniza transcripciones con las marcas de inicio de cada hablante.

    def __init__(self):
        self.__data = []

    @property
    def data(self):
        # Obtiene el resultado de la última sincronización.
        return self.__data

    def process(self, transcripcion, diarizacion):
        # Asigna a cada frase el hablante con mayor presencia en su intervalo.

        # Las frases anteriores a la primera marca de hablante se omiten porque
        # no es posible asignarles una persona de forma confiable.

        # Args:
        #     transcripcion: lista de SegmentoTranscripcion o de diccionarios
        #                    ``{hora: frase}``.
        #     diarizacion: lista de diccionarios ``{hora: persona}`` (Diarizacion.data).

        # Returns:
        #     Lista ordenada de diccionarios ``{persona: frase}``.

        frases = self.__extraer_frases(transcripcion)
        hablantes = self.__ordenar_registros(diarizacion, "diarizacion")

        if not frases or not hablantes:
            self.__data = []
            return self.__data

        tramos = self.__tramos_hablantes(hablantes)
        horas_hablantes = [hora for hora, _, _ in hablantes]
        resultado = []
        for hora_inicio, hora_fin, frase, segmento in frases:
            persona = self.__hablante_del_tramo(hora_inicio, hora_fin, tramos)
            if persona is None:
                # Sin solape (frase puntual o previa a la primera marca):
                # se usa el hablante activo en el instante de inicio.
                indice = bisect_right(horas_hablantes, hora_inicio) - 1
                if indice < 0:
                    continue
                persona = hablantes[indice][2]
            if segmento is not None:
                self.__asignar_hablante(segmento, persona)
            resultado.append({persona: frase})

        self.__data = resultado
        return self.__data

    @classmethod
    def __extraer_frases(cls, transcripcion):
        # Normaliza la entrada a (inicio, fin, frase, segmento) ordenada por tiempo.
        if not isinstance(transcripcion, list):
            raise TypeError("la transcripcion debe ser una lista")

        resultado = []
        for posicion, item in enumerate(transcripcion):
            if cls.__es_segmento(item):
                resultado.append((
                    cls.__segundo(item, "tiempoAbsolutoInicio", "inicio"),
                    cls.__segundo(item, "tiempoAbsolutoFin", "fin"),
                    item.texto,
                    item,
                ))
            elif isinstance(item, dict):
                for hora, frase in item.items():
                    resultado.append((cls.__hora_a_segundos(hora), None, frase, None))
            else:
                raise TypeError(
                    f"la transcripcion[{posicion}] debe ser un SegmentoTranscripcion "
                    "o un diccionario {hora: frase}"
                )

        return sorted(resultado, key=lambda frase: (frase[0], frase[1] if frase[1] is not None else frase[0]))

    @staticmethod
    def __es_segmento(item):
        # SegmentoTranscripcion (u objeto con texto y marcas de tiempo).
        return hasattr(item, "texto") and hasattr(item, "inicio") and hasattr(item, "fin") and not isinstance(item, dict)

    @staticmethod
    def __segundo(segmento, atributoAbsoluto, atributoRelativo):
        # Usa la marca absoluta (alineada con la diarizacion) y cae a la relativa si no existe.
        valor = getattr(segmento, atributoAbsoluto, None)
        if valor is None:
            valor = getattr(segmento, atributoRelativo, 0.0)
        return float(valor)

    @staticmethod
    def __asignar_hablante(segmento, persona):
        # Guarda el hablante en el segmento para consumo posterior (toDict, textoConHablante).
        try:
            segmento.asignarHablante(persona)
        except (AttributeError, TypeError):
            pass

    @staticmethod
    def __tramos_hablantes(hablantes):
        # Convierte las marcas en tramos continuos: cada hablante dura hasta
        # la marca del siguiente hablante distinto. El ultimo tramo queda abierto.
        tramos = []
        for indice, (hora, _, persona) in enumerate(hablantes):
            if tramos and tramos[-1][2] == persona:
                continue
            fin = None
            for hora_siguiente, _, persona_siguiente in hablantes[indice + 1:]:
                if persona_siguiente != persona:
                    fin = hora_siguiente
                    break
            tramos.append((hora, fin, persona))
        return tramos

    @staticmethod
    def __hablante_del_tramo(inicio, fin, tramos):
        # Devuelve el hablante cuyo tramo mas se superpone con [inicio, fin].
        if fin is None:
            fin = inicio
        mejor_persona = None
        mejor_solape = 0.0
        for hora, fin_tramo, persona in tramos:
            limite = fin_tramo if fin_tramo is not None else float("inf")
            solape = min(fin, limite) - max(inicio, hora)
            if solape > mejor_solape:
                mejor_solape = solape
                mejor_persona = persona
        return mejor_persona

    @classmethod
    def __ordenar_registros(cls, registros, nombre):
        if not isinstance(registros, list):
            raise TypeError(f"{nombre} debe ser una lista de diccionarios")

        resultado = []
        for posicion, registro in enumerate(registros):
            if not isinstance(registro, dict):
                raise TypeError(f"{nombre}[{posicion}] debe ser un diccionario")
            for hora, valor in registro.items():
                resultado.append((cls.__hora_a_segundos(hora), posicion, valor))

        return sorted(resultado, key=lambda registro: (registro[0], registro[1]))

    @staticmethod
    def __hora_a_segundos(hora):
        # Convierte una hora numérica, MM:SS o HH:MM:SS a segundos.
        if isinstance(hora, Real) and not isinstance(hora, bool):
            return float(hora)

        if not isinstance(hora, str):
            raise TypeError("La hora debe ser un numero o una cadena de tiempo")

        texto = hora.strip()
        try:
            return float(texto)
        except ValueError:
            pass

        partes = texto.split(":")
        if len(partes) not in (2, 3):
            raise ValueError(f"Hora invalida: {hora!r}")

        try:
            valores = [float(parte) for parte in partes]
        except ValueError as error:
            raise ValueError(f"Hora invalida: {hora!r}") from error

        if any(valor < 0 for valor in valores):
            raise ValueError(f"Hora invalida: {hora!r}")

        if len(valores) == 2:
            minutos, segundos = valores
            return minutos * 60 + segundos

        horas, minutos, segundos = valores
        return horas * 3600 + minutos * 60 + segundos
