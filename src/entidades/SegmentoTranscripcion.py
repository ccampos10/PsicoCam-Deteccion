from datetime import datetime, timedelta


class SegmentoTranscripcion:
    # Segmento individual de texto transcrito con su respectiva marca horaria.

    def __init__(self, texto: str, inicio: float, fin: float,
                 nBox: int = None,
                 tiempoBaseMonotono: float = 0.0,
                 fechaBase: datetime = None,
                 hablante: str = None,
                 palabras: list[dict] = None,
                 probabilidadNoVoz: float = 0.0,
                 logProbPromedio: float = 0.0):
        self.__texto = (texto or "").strip()
        self.__inicio = max(0.0, float(inicio))
        self.__fin = max(self.__inicio, float(fin))
        self.__nBox = nBox
        self.__tiempoBaseMonotono = float(tiempoBaseMonotono or 0.0)
        self.__fechaBase = fechaBase
        self.__hablante = hablante.strip() if isinstance(hablante, str) and hablante.strip() else None
        self.__probabilidadNoVoz = float(probabilidadNoVoz or 0.0)
        self.__logProbPromedio = float(logProbPromedio or 0.0)
        self.__palabras = self.__normalizarPalabras(palabras)

    def __normalizarPalabras(self, palabras: list[dict]) -> list[dict]:
        if not palabras:
            return []
        resultado = []
        for p in palabras:
            if not isinstance(p, dict):
                continue
            textoPalabra = (p.get("palabra") or p.get("word") or "").strip()
            if not textoPalabra:
                continue
            iniRel = max(0.0, float(p.get("inicio", p.get("start", self.__inicio))))
            finRel = max(iniRel, float(p.get("fin", p.get("end", iniRel))))
            hablantePalabra = p.get("hablante") or p.get("speaker") or self.__hablante
            resultado.append({
                "palabra": textoPalabra,
                "inicio": round(iniRel, 3),
                "fin": round(finRel, 3),
                "inicio_absoluto": round(self.__tiempoBaseMonotono + iniRel, 3),
                "fin_absoluto": round(self.__tiempoBaseMonotono + finRel, 3),
                "probabilidad": round(float(p.get("probabilidad", p.get("probability", 1.0))), 4),
                "hablante": hablantePalabra,
            })
        return resultado

    @property
    def texto(self) -> str:
        # Texto transcrito en el segmento.
        return self.__texto

    @property
    def hablante(self) -> str:
        # Identificador del hablante asignado por diarizacion (ej. "Persona 1", "Persona 2").
        return self.__hablante

    @hablante.setter
    def hablante(self, valor: str):
        self.asignarHablante(valor)

    def asignarHablante(self, hablante: str, actualizarPalabrasSinHablante: bool = True):
        """Asigna la etiqueta del hablante (ej. 'Persona 1') al segmento."""
        self.__hablante = hablante.strip() if isinstance(hablante, str) and hablante.strip() else None
        if actualizarPalabrasSinHablante and self.__palabras:
            for p in self.__palabras:
                if not p.get("hablante"):
                    p["hablante"] = self.__hablante
        return self

    @property
    def textoConHablante(self) -> str:
        # Formato directo "Persona X: texto" listo para el LLM y registro de conversacion.
        if self.__hablante:
            return f"{self.__hablante}: {self.__texto}"
        return self.__texto

    @property
    def palabras(self) -> list[dict]:
        # Lista de palabras con marcas horarias relativas y absolutas para diarizacion fina.
        return [dict(p) for p in self.__palabras]

    @property
    def probabilidadNoVoz(self) -> float:
        return self.__probabilidadNoVoz

    @property
    def logProbPromedio(self) -> float:
        return self.__logProbPromedio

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
    def tiempoBaseMonotono(self) -> float:
        return self.__tiempoBaseMonotono

    @property
    def fechaBase(self) -> datetime:
        return self.__fechaBase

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

    def solapaCon(self, inicio: float, fin: float, usarTiempoAbsoluto: bool = False) -> float:
        """Calcula los segundos de superposicion entre este segmento y un rango [inicio, fin].
        Util para sincronizar con los segmentos entregados por el modelo de diarizacion.
        """
        segInicio = self.tiempoAbsolutoInicio if usarTiempoAbsoluto else self.__inicio
        segFin = self.tiempoAbsolutoFin if usarTiempoAbsoluto else self.__fin
        inicioCruza = max(segInicio, float(inicio))
        finCruza = min(segFin, float(fin))
        return max(0.0, finCruza - inicioCruza)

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
            "hablante": self.__hablante,
            "persona": self.__hablante or "desconocido",
            "texto": self.__texto,
            "frase": self.__texto,
            "texto_con_hablante": self.textoConHablante,
            "inicio": round(self.__inicio, 3),
            "fin": round(self.__fin, 3),
            "inicio_absoluto": round(self.tiempoAbsolutoInicio, 3),
            "fin_absoluto": round(self.tiempoAbsolutoFin, 3),
            "marca_horaria": self.marcaHoraria,
            "marcaHoraria": self.marcaHoraria,
            "rango_horario": self.marcaHorariaTexto,
            "palabras": self.palabras,
            "no_speech_prob": round(self.__probabilidadNoVoz, 4),
            "avg_logprob": round(self.__logProbPromedio, 4),
        }

    def keys(self):
        return self.toDict().keys()

    def __getitem__(self, clave: str):
        """Permite acceder al segmento como diccionario (ej. seg['texto'], seg['marca_horaria'])."""
        mapa = {
            "texto": self.__texto,
            "text": self.__texto,
            "frase": self.__texto,
            "hablante": self.__hablante,
            "speaker": self.__hablante,
            "persona": self.__hablante or "desconocido",
            "texto_con_hablante": self.textoConHablante,
            "inicio": self.__inicio,
            "start": self.__inicio,
            "fin": self.__fin,
            "end": self.__fin,
            "inicio_absoluto": self.tiempoAbsolutoInicio,
            "fin_absoluto": self.tiempoAbsolutoFin,
            "marca_horaria": self.marcaHoraria,
            "marcaHoraria": self.marcaHoraria,
            "timestamp": (self.__inicio, self.__fin),
            "rango_horario": self.marcaHorariaTexto,
            "palabras": self.palabras,
            "words": self.palabras,
            "no_speech_prob": self.__probabilidadNoVoz,
            "avg_logprob": self.__logProbPromedio,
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
        etiquetaHablante = f", hablante: \"{self.__hablante}\"" if self.__hablante else ""
        return (f"{{ nBox: {self.__nBox}{etiquetaHablante}, texto: \"{self.__texto}\", "
                f"inicio: {self.__inicio:.3f}s, fin: {self.__fin:.3f}s, "
                f"marcaHoraria: \"{self.marcaHorariaTexto}\" }}")

    def __repr__(self) -> str:
        return f"SegmentoTranscripcion({self.toJSON})"