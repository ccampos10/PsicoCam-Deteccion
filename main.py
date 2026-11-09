import atexit
import os
from dotenv import load_dotenv
from src.Dominio.orquestador import Orquestador
from src.Adaptadores.scrapingSMILE import ScrapingSMILE

# Box -1 corresponde a la sala espejo
BOXS_CONTROLADOS = [-1,1,2,3,4,5]
VERBOSE = True

def validarDotEnv():
    return

def main():
    load_dotenv()
    validarDotEnv()
    erpTest = os.getenv("SMILE_TEST", "false").lower() == "true"
    orq = Orquestador(BOXS_CONTROLADOS, adaptador_clinico=ScrapingSMILE() if not erpTest else None)
    atexit.register(orq.parar)
    orq.ejecutar()

if __name__ == "__main__":
    main()