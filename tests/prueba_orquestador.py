import os
import sys
import time
import random
from datetime import datetime, timedelta

_real_sleep = time.sleep 

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

import Dominio.orquestador as modulo_orquestador
from Dominio.orquestador import Orquestador
from Interfaces.IHorarioClinico import IHorarioClinico
from Interfaces.IHorarioOperacion import IHorarioOperacion
from entidades.SesionClinica import SesionClinica

class RelojVirtual:
    def __init__(self):
        hoy = datetime.now()
        self.tiempo_actual = hoy.replace(hour=7, minute=59, second=50, microsecond=0)

    def now(self):
        return self.tiempo_actual

    def avanzar(self, segundos):
        if segundos > 60:
            _real_sleep(3)
        self.tiempo_actual += timedelta(seconds=segundos)

reloj = RelojVirtual()

class MockDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        return reloj.now()

modulo_orquestador.datetime = MockDatetime
modulo_orquestador.time.sleep = reloj.avanzar

class MockOperacionVirtual(IHorarioOperacion):
    def obtenerHorario(self) -> tuple[datetime, datetime]:
        hoy = reloj.now()
        inicio = hoy.replace(hour=8, minute=0, second=0, microsecond=0)
        fin = hoy.replace(hour=20, minute=0, second=0, microsecond=0)
        
        if hoy >= fin:
            inicio += timedelta(days=1)
            fin += timedelta(days=1)
            
        return inicio, fin

class MockClinicoVirtual(IHorarioClinico):
    def __init__(self):
        self.fecha_generada = None
        self.sesiones_dia = []

    def obtenerHorarioDiario(self) -> list[SesionClinica]:
        hoy = reloj.now()
        fecha_str = hoy.strftime('%Y-%m-%d')
        
        if self.fecha_generada != fecha_str:
            self.fecha_generada = fecha_str
            self.sesiones_dia = []
            inicio_op = hoy.replace(hour=8, minute=0, second=0, microsecond=0)
            
            # Generar de 2 a 5 reuniones en horas aleatorias sin repetirse
            num_sesiones = random.randint(2, 5)
            horas_elegidas = random.sample(range(0, 11), num_sesiones)
            
            for hora_adicional in sorted(horas_elegidas):
                box = random.randint(1, 5)
                self.sesiones_dia.append(
                    SesionClinica(
                        inicio_op + timedelta(hours=hora_adicional),
                        inicio_op + timedelta(hours=hora_adicional, minutes=50),
                        box,
                        f"supervisor{box}@cl"
                    )
                )
            _real_sleep(3) 
        else:
            # 30% de probabilidad de que una sesión futura sea eliminada (cancelada)
            sesiones_futuras = [s for s in self.sesiones_dia if s.horaInicio >= hoy]
            if sesiones_futuras and random.random() <= 0.30:
                victima = random.choice(sesiones_futuras)
                self.sesiones_dia.remove(victima)
                
        return self.sesiones_dia

    def confirmarSesion(self, sesion: SesionClinica) -> bool:
        return True

def main():
    adaptador_clinico = MockClinicoVirtual()
    adaptador_operativo = MockOperacionVirtual()
    
    orquestador = Orquestador(adaptador_clinico, adaptador_operativo, cantidad_boxes=5)
    
    def iniciarProcesoMock(nBox):
        print(f">>> [REALIZANDO GRABACION EN BOX {nBox}] <<<")
        _real_sleep(3)
        
    orquestador.iniciarProceso = iniciarProcesoMock
    
    try:
        orquestador.ejecutar()
    except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    main()