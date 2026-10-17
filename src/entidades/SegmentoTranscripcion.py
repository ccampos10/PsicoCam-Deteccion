from datetime import datetime, timedelta


class SegmentoTranscripcion:
    # Segmento individual de texto transcrito con su respectiva marca horaria.

    def __init__(self, texto: str, inicio: float, fin: float,
                 nBox: int = None,
                 tiempoBaseMonotono: float = 0.0,
                 fechaBase: datetime = None):
        self.__texto = (texto or "").strip()
        self.__inicio = max(0.0, float(inicio))
        self.__fin = max(self.__inicio, float(fin))
        self.__nBox = nBox
        self.__tiempoBaseMonotono = float(tiempoBaseMonotono or 0.0)
        self.__fechaBase = fechaBase

    @property
    def texto(self) -> str:
        # Texto transcrito en el segmento.
        return self.__texto

    @property
    def inicio(self) -> float:
        # Segundo de inicio relativo al bloque de audio.
        return self.__inicio

    @property
    def fin(self) -> float:
        # Segundo de termino relativo al bloque de audio.
        return self.__fin

    @property
    def duracion(self) -> float:
        return self.__fin - self.__inicio

    @property
    def tiempoAbsolutoInicio(self) -> float:
        # Marca de tiempo monotona exacta de inicio (alineada con TramaAudiovisual.tiempo).
        return self.__tiempoBaseMonotono + self.__inicio

    @property
    def tiempoAbsolutoFin(self) -> float:
        # Marca de tiempo monotona exacta de fin (alineada con TramaAudiovisual.tiempo).
        return self.__tiempoBaseMonotono + self.__fin

    @property
    def fechaHoraInicio(self) -> datetime:
        # Marca horaria en reloj de pared (datetime) del inicio del segmento.
        if self.__fechaBase is None:
            return None
        return self.__fechaBase + timedelta(seconds=self.__inicio)

    @property
    def fechaHoraFin(self) -> datetime:
        # Marca horaria en reloj de pared (datetime) del fin del segmento.
        if self.__fechaBase is None:
            return None
        return self.__fechaBase + timedelta(seconds=self.__fin)

    @property
    def marcaHoraria(self) -> dict:
        # Estructura de marca horaria con tiempos relativos, absolutos y formateados.
        return {
            "inicio": round(self.__inicio, 3),
            "fin": round(self.__fin, 3),
            "inicio_absoluto": round(self.tiempoAbsolutoInicio, 3),
            "fin_absoluto": round(self.tiempoAbsolutoFin, 3),
            "rango": self.marcaHorariaTexto,
            "hora_inicio": self.fechaHoraInicio.isoformat() if self.fechaHoraInicio else None,
            "hora_fin": self.fechaHoraFin.isoformat() if self.fechaHoraFin else None,
        }

    @property
    def marcaHorariaTexto(self) -> str:
        # Representacion legible del intervalo temporal (HH:MM:SS.mmm -> HH:MM:SS.mmm).
        return f"{self.__formatearSegundos(self.__inicio)} -> {self.__formatearSegundos(self.__fin)}"

    @property
    def nBox(self) -> int:
        return self.__nBox

    def toDict(self) -> dict:
        return {
            "nBox": self.__nBox,
            "texto": self.__texto,
            "inicio": round(self.__inicio, 3),
            "fin": round(self.__fin, 3),
            "marca_horaria": self.marcaHoraria,
            "marcaHoraria": self.marcaHoraria,
            "rango_horario": self.marcaHorariaTexto,
        }

    def keys(self):
        return self.toDict().keys()

    def __getitem__(self, clave: str):
        """Permite acceder al segmento como diccionario (ej. seg['texto'], seg['marca_horaria'])."""
        mapa = {
            "texto": self.__texto,
            "text": self.__texto,
            "inicio": self.__inicio,
            "start": self.__inicio,
            "fin": self.__fin,
            "end": self.__fin,
            "marca_horaria": self.marcaHoraria,
            "marcaHoraria": self.marcaHoraria,
            "timestamp": (self.__inicio, self.__fin),
            "rango_horario": self.marcaHorariaTexto,
            "nBox": self.__nBox,
        }
        if clave in mapa:
            return mapa[clave]
        raise KeyError(f"Clave '{clave}' no encontrada en SegmentoTranscripcion")

    @staticmethod
    def __formatearSegundos(segundos: float) -> str:
        milisegundos = int(round((segundos - int(segundos)) * 1000))
        segundos_totales = int(segundos)
        horas, resto = divmod(segundos_totales, 3600)
        minutos, segs = divmod(resto, 60)
        return f"{horas:02d}:{minutos:02d}:{segs:02d}.{milisegundos:03d}"

    @property
    def toJSON(self) -> str:
        return (f"{{ nBox: {self.__nBox}, texto: \"{self.__texto}\", "
                f"inicio: {self.__inicio:.3f}s, fin: {self.__fin:.3f}s, "
                f"marcaHoraria: \"{self.marcaHorariaTexto}\" }}")

    def __repr__(self) -> str:
        return f"SegmentoTranscripcion({self.toJSON})"