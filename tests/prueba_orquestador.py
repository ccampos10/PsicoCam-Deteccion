import argparse
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

RAIZ_PROYECTO = Path(__file__).resolve().parents[1]
RUTA_SRC = RAIZ_PROYECTO / "src"
for ruta in (str(RAIZ_PROYECTO), str(RUTA_SRC)):
    if ruta not in sys.path:
        sys.path.insert(0, ruta)

os.environ["VERBOSE"] = "True"
_real_sleep = time.sleep

import src.Dominio.orquestador as modulo_orquestador
from src.Dominio.orquestador import Orquestador
from src.Dominio.debug import Debug
from src.Interfaces.IHorarioClinico import IHorarioClinico
from src.Interfaces.IHorarioOperacion import IHorarioOperacion
from src.Interfaces.IRegistroBitacora import IRegistroBitacora
from src.entidades.SesionClinica import SesionClinica
from src.entidades.SystemInfo import SystemInfo


class FinDeSimulacion(BaseException):
    """Excepción de control (hereda de BaseException para no ser capturada por 'except Exception')
    que detiene limpiamente el bucle infinito del Orquestador al terminar la prueba."""
    pass


class BucleInfinitoDetectado(BaseException):
    """Se lanza si el Orquestador itera repetidamente sin avanzar el reloj virtual."""
    pass


class RelojVirtual:
    def __init__(self, fecha_base: datetime, pausa_real: float = 0.0):
        self.tiempo_actual = fecha_base.replace(hour=7, minute=55, second=0, microsecond=0)
        self.pausa_real = pausa_real
        self.historial_sleeps = []
        self.consultas_now_mismo_segundo = 0
        self.ultimo_now = None

    def now(self) -> datetime:
        if self.ultimo_now == self.tiempo_actual:
            self.consultas_now_mismo_segundo += 1
            if self.consultas_now_mismo_segundo > 150:
                raise BucleInfinitoDetectado(
                    f"El Orquestador realizó >150 iteraciones sin hacer sleep en {self.tiempo_actual}"
                )
        else:
            self.ultimo_now = self.tiempo_actual
            self.consultas_now_mismo_segundo = 0
        return self.tiempo_actual

    def avanzar(self, segundos: float):
        print(
            f"\033[38;5;14m[RELOJ VIRTUAL] ({self.tiempo_actual.strftime('%Y-%m-%d %H:%M:%S')}) "
            f"-> Durmiendo {segundos:.1f}s hasta "
            f"{(self.tiempo_actual + timedelta(seconds=segundos)).strftime('%Y-%m-%d %H:%M:%S')}\033[0m"
        )
        self.historial_sleeps.append((self.tiempo_actual, segundos))
        if segundos < 0:
            print(f"\033[38;5;9m[ALERTA TEST] Se intentó hacer time.sleep con valor negativo: {segundos}s\033[0m")
            return
        if self.pausa_real > 0 and segundos >= 60:
            _real_sleep(self.pausa_real)
        self.tiempo_actual += timedelta(seconds=segundos)
        self.consultas_now_mismo_segundo = 0


class BitacoraSimulada(IRegistroBitacora):
    def __init__(self, reloj: RelojVirtual):
        self.reloj = reloj
        self.eventos = []

    def registrar(self, error: SystemInfo, usuario="Sistema", accion="registrar_error", alerta=None):
        registro = {
            "hora_virtual": self.reloj.now(),
            "nivel": getattr(error.nivel, "value", str(error.nivel)),
            "descripcion": error.descripcion,
        }
        self.eventos.append(registro)
        print(f"\033[38;5;13m[BITACORA MOCK] ({registro['nivel']}) {registro['descripcion']}\033[0m")


class MediaMTXSimulado:
    def __init__(self):
        self.activo = False

    def iniciarMediaMTX(self):
        self.activo = True
        print("\033[38;5;10m[MEDIAMTX MOCK] Servicio MediaMTX simulado iniciado (sin abrir ejecutable).\033[0m")

    def detener(self):
        self.activo = False
        print("\033[38;5;11m[MEDIAMTX MOCK] Servicio MediaMTX simulado detenido.\033[0m")


class GestorProcesosSimulado:
    """Reemplaza a GestorProcesos impidiendo que se inicie el Pipeline real,
    pero registrando cada llamada y auditando posibles inconsistencias."""

    def __init__(self, reloj: RelojVirtual, boxs_controlados: list):
        self.reloj = reloj
        self.boxs_controlados = set(boxs_controlados)
        self.boxes_activos: dict[int, dict] = {}
        self.historial_eventos = []
        self.anomalias = []

    def iniciar_proceso(self, nBox: int, supervisor: str):
        ahora = self.reloj.now()
        self.historial_eventos.append(("INICIAR", ahora, nBox, supervisor))

        if nBox not in self.boxs_controlados:
            msg = f"[{ahora}] Se inició proceso en BOX {nBox}, pero NO está en boxs_controlados {sorted(self.boxs_controlados)}"
            self.anomalias.append(msg)
            print(f"\033[38;5;9m[ANOMALIA DETECTADA] {msg}\033[0m")

        if nBox in self.boxes_activos:
            previo = self.boxes_activos[nBox]
            msg = (
                f"[{ahora}] Colisión en BOX {nBox}: Ya tenía un proceso activo desde "
                f"{previo['inicio'].strftime('%H:%M:%S')} (sup: {previo['supervisor']}) "
                f"y se intentó iniciar otro (sup: {supervisor})"
            )
            self.anomalias.append(msg)
            print(f"\033[38;5;9m[ANOMALIA DETECTADA] {msg}\033[0m")
            raise Exception(f"Ya existe un proceso para el BOX-{nBox}")

        self.boxes_activos[nBox] = {"inicio": ahora, "supervisor": supervisor}
        print(
            f"\033[38;5;10m>>> [PIPELINE SIMULADO - INICIAR] ({ahora.strftime('%H:%M:%S')}) "
            f"BOX={nBox} | Supervisor={supervisor} | Activos={list(self.boxes_activos.keys())} <<<\033[0m"
        )

    def detener_proceso(self, nBox: int):
        ahora = self.reloj.now()
        self.historial_eventos.append(("DETENER", ahora, nBox, None))

        if nBox not in self.boxes_activos:
            msg = f"[{ahora}] Se llamó detener_proceso({nBox}), pero el BOX {nBox} NO estaba activo."
            self.anomalias.append(msg)
            print(f"\033[38;5;9m[ANOMALIA DETECTADA] {msg}\033[0m")
            return

        datos = self.boxes_activos.pop(nBox)
        duracion = (ahora - datos["inicio"]).total_seconds() / 60.0
        if duracion <= 0:
            msg = f"[{ahora}] Proceso en BOX {nBox} tuvo duración <= 0 min ({duracion:.1f} min)."
            self.anomalias.append(msg)
            print(f"\033[38;5;9m[ANOMALIA DETECTADA] {msg}\033[0m")

        print(
            f"\033[38;5;11m<<< [PIPELINE SIMULADO - DETENER] ({ahora.strftime('%H:%M:%S')}) "
            f"BOX={nBox} (duró {duracion:.1f} min) | Activos={list(self.boxes_activos.keys())} <<<\033[0m"
        )

    def detener_todos(self):
        ahora = self.reloj.now()
        self.historial_eventos.append(("DETENER_TODOS", ahora, list(self.boxes_activos.keys()), None))
        print(
            f"\033[38;5;11m<<< [PIPELINE SIMULADO - DETENER TODOS] ({ahora.strftime('%H:%M:%S')}) "
            f"Deteniendo boxes: {list(self.boxes_activos.keys())} <<<\033[0m"
        )
        self.boxes_activos.clear()


class EscenarioOperacionVirtual(IHorarioOperacion):
    def __init__(self, reloj: RelojVirtual, fecha_base: datetime):
        self.reloj = reloj
        self.fecha_base = fecha_base.replace(hour=0, minute=0, second=0, microsecond=0)
        self.llamadas = 0

    def obtenerHorario(self) -> tuple[datetime, datetime]:
        self.llamadas += 1
        ahora = self.reloj.now()
        dia_idx = (ahora.date() - self.fecha_base.date()).days

        if ahora.hour >= 20:
            dia_idx += 1

        print(f"\n\033[1;36m================ CONFIGURANDO HORARIO OPERATIVO (DÍA {dia_idx + 1}) ================\033[0m")

        # Simular caída de MongoDB cuando ya son más de las 22:00 para probar el fallback
        if dia_idx == 4 and self.llamadas == 5:
            # Adelantamos el reloj a las 22:30 para ver qué pasa cuando falla obtenerHorario() de noche
            self.reloj.tiempo_actual = ahora.replace(hour=22, minute=30, second=0, microsecond=0)
            raise RuntimeError("Fallo simulado de conexión a MongoDB en obtenerHorario() a las 22:30")

        if dia_idx >= 5:
            raise FinDeSimulacion("Se completaron todos los días de prueba.")

        dia_objetivo = self.fecha_base + timedelta(days=dia_idx)
        inicio = dia_objetivo.replace(hour=8, minute=0, second=0, microsecond=0)
        fin = dia_objetivo.replace(hour=20, minute=0, second=0, microsecond=0)
        return inicio, fin


class EscenarioClinicoExtremo(IHorarioClinico):
    """Agenda diseñada con casos borde extremos por cada día simulado."""

    def __init__(self, reloj: RelojVirtual, fecha_base: datetime, gestor_simulado: GestorProcesosSimulado):
        self.reloj = reloj
        self.fecha_base = fecha_base.replace(hour=0, minute=0, second=0, microsecond=0)
        self.gestor = gestor_simulado
        self.sesiones_canceladas_al_confirmar = set()
        self.simular_latencia_confirmacion = False
        self.simular_caida_confirmacion = False

    def obtenerHorarioDiario(self) -> list[SesionClinica]:
        ahora = self.reloj.now()
        dia_idx = (ahora.date() - self.fecha_base.date()).days
        base = ahora.replace(hour=8, minute=0, second=0, microsecond=0)

        # Bordes exactos, simultáneas, sala espejo (-1), back-to-back y cancelación dinámica
        if dia_idx == 0:
            sesiones = [
                # Inicia exactamente a la hora de apertura (08:00:00)
                SesionClinica(base, base + timedelta(minutes=50), 1, "sup_apertura@cl"),
                # 3 sesiones simultáneas a las 09:00 (incluye Box -1 y Box 3 que se cancelará al confirmar)
                SesionClinica(base + timedelta(hours=1), base + timedelta(hours=1, minutes=50), -1, "sup_espejo@cl"),
                SesionClinica(base + timedelta(hours=1), base + timedelta(hours=1, minutes=50), 2, "sup_box2_a@cl"),
                SesionClinica(base + timedelta(hours=1), base + timedelta(hours=1, minutes=50), 3, "sup_cancelada@cl"),
                # Back-to-back exacto en Box 2 (inicia a las 09:50:00, justo cuando termina la anterior)
                SesionClinica(base + timedelta(hours=1, minutes=50), base + timedelta(hours=2, minutes=40), 2, "sup_box2_b@cl"),
            ]
            self.sesiones_canceladas_al_confirmar = {"sup_cancelada@cl"}
            # Sesión de las 12:00 que existe temprano pero se elimina de la agenda después de las 09:30
            if ahora < base + timedelta(hours=1, minutes=30):
                sesiones.append(
                    SesionClinica(base + timedelta(hours=4), base + timedelta(hours=4, minutes=50), 4, "sup_borrada_dinamica@cl")
                )
            return sesiones

        # Inicio a las 08:00 en cambio de día, solapamiento en mismo box, duración 0/negativa, box 99 y cierre
        elif dia_idx == 1:
            self.sesiones_canceladas_al_confirmar.clear()
            return [
                # Sesión a las 08:00:00 en el Día 2 (¿Se pierde por 'hora > ahora' tras el sleep matutino?)
                SesionClinica(base, base + timedelta(minutes=45), 1, "sup_dia2_8am@cl"),
                # Solapamiento en el mismo Box 1 (10:00-11:00 y 10:30-11:30)
                SesionClinica(base + timedelta(hours=2), base + timedelta(hours=3), 1, "sup_solapada_1@cl"),
                SesionClinica(base + timedelta(hours=2, minutes=30), base + timedelta(hours=3, minutes=30), 1, "sup_solapada_2@cl"),
                # Duración 0 (12:00 a 12:00) y Duración negativa (13:00 a 12:30)
                SesionClinica(base + timedelta(hours=4), base + timedelta(hours=4), 4, "sup_duracion_cero@cl"),
                SesionClinica(base + timedelta(hours=5), base + timedelta(hours=4, minutes=30), 5, "sup_duracion_negativa@cl"),
                # Box 99 (No está en BOXS_CONTROLADOS)
                SesionClinica(base + timedelta(hours=6), base + timedelta(hours=6, minutes=30), 99, "sup_box99@cl"),
                # Sesión que cruza fin_operaciones (19:30 a 20:30) y sesión fuera de horario (21:00 a 21:45)
                SesionClinica(base + timedelta(hours=11, minutes=30), base + timedelta(hours=12, minutes=30), 3, "sup_cruza_cierre@cl"),
                SesionClinica(base + timedelta(hours=13), base + timedelta(hours=13, minutes=45), 2, "sup_fuera_horario@cl"),
            ]

        # Latencia en confirmarSesion (sesiones separadas por 2 segundos) y sesión que ya empezó
        elif dia_idx == 2:
            sesiones = [
                # Sesión a las 09:00:00 y otra a las 09:00:02. confirmarSesion tardará 5s simulados.
                SesionClinica(base + timedelta(hours=1), base + timedelta(hours=1, minutes=30), 1, "sup_latencia_1@cl"),
                SesionClinica(base + timedelta(hours=1, seconds=2), base + timedelta(hours=1, minutes=30), 2, "sup_latencia_2@cl"),
                # Disparador a las 10:00 para refrescar programación
                SesionClinica(base + timedelta(hours=2), base + timedelta(hours=2, minutes=30), 3, "sup_trigger_10am@cl"),
            ]
            # Cuando son las 10:00:00, aparece en la agenda una sesión en Box 4 que empezó a las 09:55 y termina 10:45
            if ahora >= base + timedelta(hours=2):
                sesiones.append(
                    SesionClinica(base + timedelta(hours=1, minutes=55), base + timedelta(hours=2, minutes=45), 4, "sup_ya_iniciada@cl")
                )
            return sesiones

        # Caída del adaptador clínico al confirmar sesión -> Modo Emergencia
        elif dia_idx == 3:
            return [
                SesionClinica(base + timedelta(hours=1), base + timedelta(hours=1, minutes=45), 1, "sup_normal_dia4@cl"),
                SesionClinica(base + timedelta(hours=3), base + timedelta(hours=3, minutes=45), 2, "sup_explota_smile@cl"),
            ]

        return []

    def confirmarSesion(self, sesion: SesionClinica) -> bool:
        if sesion.supervisorEmail == "sup_latencia_1@cl":
            print("\033[38;5;14m[SIMULACION] confirmarSesion tardando 5 segundos por latencia de red...\033[0m")
            self.reloj.tiempo_actual += timedelta(seconds=5)

        if sesion.supervisorEmail == "sup_explota_smile@cl":
            raise ConnectionError("Caída simulada de SMILE durante confirmarSesion()")

        if sesion.supervisorEmail in self.sesiones_canceladas_al_confirmar:
            return False
        return True


def main():
    parser = argparse.ArgumentParser(description="Prueba de flujo completo y casos borde para Orquestador")
    parser.add_argument("--pausa", type=float, default=0.0, help="Segundos reales de espera en cada salto largo (por defecto 0.0)")
    args = parser.parse_args()

    fecha_base = datetime(2026, 11, 6, 7, 55, 0)
    reloj = RelojVirtual(fecha_base=fecha_base, pausa_real=args.pausa)

    class MockDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return reloj.now()

    modulo_orquestador.datetime = MockDatetime
    modulo_orquestador.time.sleep = reloj.avanzar

    boxs_controlados = [-1, 1, 2, 3, 4, 5]
    bitacora_sim = BitacoraSimulada(reloj)
    mediamtx_sim = MediaMTXSimulado()
    gestor_sim = GestorProcesosSimulado(reloj, boxs_controlados)
    operativo_sim = EscenarioOperacionVirtual(reloj, fecha_base)
    clinico_sim = EscenarioClinicoExtremo(reloj, fecha_base, gestor_sim)

    with patch("src.Dominio.orquestador.GestorProcesos", return_value=gestor_sim), \
         patch("src.Dominio.orquestador.MediaMTX", return_value=mediamtx_sim):
        orquestador = Orquestador(
            boxs_controlados=boxs_controlados,
            adaptador_clinico=clinico_sim,
            adaptador_operativo=operativo_sim,
            bitacora=bitacora_sim,
        )

        print("\n\033[1;32m=== INICIANDO SIMULACIÓN DE FLUJO COMPLETO DEL ORQUESTADOR ===\033[0m")
        try:
            orquestador.ejecutar()
        except FinDeSimulacion as fin:
            print(f"\n\033[1;32m[FIN SIMULACION] {fin}\033[0m")
        except BucleInfinitoDetectado as loop_err:
            msg = f"Bucle infinito detectado: {loop_err}"
            gestor_sim.anomalias.append(msg)
            print(f"\n\033[1;31m[CORTE DE EMERGENCIA] {msg}\033[0m")
        except KeyboardInterrupt:
            print("\nSimulación interrumpida por el usuario.")

    # Verificaciones post-ejecución de sesiones que nunca se iniciaron
    supervisores_iniciados = {sup for accion, _, _, sup in gestor_sim.historial_eventos if accion == "INICIAR"}
    esperadas_que_podrian_perderse = {
        "sup_apertura@cl": "Día 1 - Sesión 08:00:00 (exactamente en hora de apertura)",
        "sup_dia2_8am@cl": "Día 2 - Sesión 08:00:00 tras cambio de día (hora == ahora)",
        "sup_latencia_2@cl": "Día 3 - Sesión 09:00:02 tras latencia de 5s en confirmación previa",
        "sup_ya_iniciada@cl": "Día 3 - Sesión en curso (09:55 a 10:45) detectada a las 10:00",
    }
    for sup, desc in esperadas_que_podrian_perderse.items():
        if sup not in supervisores_iniciados:
            gestor_sim.anomalias.append(f"Sesión omitida nunca iniciada: {desc} ({sup})")

    if "sup_fuera_horario@cl" in supervisores_iniciados:
        gestor_sim.anomalias.append("Se inició una sesión fuera del horario de operación (21:00)")

    print("\n" + "=" * 75)
    print("RESUMEN DE HALLAZGOS Y CASOS BORDE EN ORQUESTADOR")
    print("=" * 75)
    print(f"Total eventos de proceso (iniciar/detener): {len(gestor_sim.historial_eventos)}")
    print(f"Total registros en bitácora:                {len(bitacora_sim.eventos)}")
    print(f"Anomalías / Casos borde detectados:         {len(gestor_sim.anomalias)}")
    for idx, anomalia in enumerate(gestor_sim.anomalias, 1):
        print(f"  {idx}. \033[38;5;9m{anomalia}\033[0m")
    print("=" * 75)


if __name__ == "__main__":
    main()