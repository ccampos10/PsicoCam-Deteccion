# Filtro que asigna cada frase transcrita a un hablante.


from bisect import bisect_right
from numbers import Real

from Dominio.Filtros.filtro import Filtro


class Sincronizacion(Filtro):
    # Sincroniza transcripciones con las marcas de inicio de cada hablante.

    def __init__(self):
        self.__data = []

    @property
    def data(self):
        # Obtiene el resultado de la última sincronización.
        return self.__data

    def process(self, v1, v2):
        # Asigna a cada frase el hablante activo en su marca de tiempo.

        # Las frases anteriores a la primera marca de hablante se omiten porque
        # no es posible asignarles una persona de forma confiable.

        #Args:
        #    v1: Lista de diccionarios ``{hora: frase}`` de transcripcion.
        #    v2: Lista de diccionarios ``{hora: persona}`` de diarizacion.

        #Returns:
        #    Lista ordenada de diccionarios ``{persona: frase}``.
        transcripciones = self.__ordenar_registros(v1, "v1")
        hablantes = self.__ordenar_registros(v2, "v2")

        if not transcripciones or not hablantes:
            self.__data = []
            return self.__data

        horas_hablantes = [hora for hora, _, _ in hablantes]
        resultado = []
        for hora, _, frase in transcripciones:
            indice = bisect_right(horas_hablantes, hora) - 1
            if indice >= 0:
                persona = hablantes[indice][2]
                resultado.append({persona: frase})

        self.__data = resultado
        return self.__data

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
