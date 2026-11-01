import os

from src.Adaptadores.scrapingSMILE import ScrapingSMILE
from dotenv import load_dotenv

load_dotenv()

ssmile = ScrapingSMILE(os.getenv("SMILE_USER"), os.getenv("SMILE_PASSWORD"), os.getenv("SMILE_URL_BASE"), os.getenv("SMILE_CLAVE_PRIVADA") or None, proxy=True)

agenda = ssmile.obtenerHorarioDiario()

for sesion in agenda:
    print(f"Hora inicio: {sesion.horaInicio}")
    print(f"Hora termino: {sesion.horaTermino}")
    print(f"Numero de box: {sesion.nBox}")
    print(f"Supervisor: {sesion.supervisorEmail}")
    print(f"Numero de cita: {sesion.nCita}")
    print("")
conf = ssmile.confirmarSesion(agenda[0])
if conf:
    print("Confirmado")
else:
    print("No confirmado")
    raise Exception()


# ========================================================================================================
# =                                                                                                      =
# =             Ejecutar desde la raiz del proyecto con python -m tests.test_scraping                    =
# =                                                                                                      =
# ========================================================================================================