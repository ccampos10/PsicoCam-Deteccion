import atexit
from dotenv import load_dotenv
from src.Dominio.orquestador import Orquestador

# Box -1 corresponde a la sala espejo
BOXS_CONTROLADOS = [-1,1,2,3,4,5]
VERBOSE = True

def validarDotEnv():
    return

def main():
    load_dotenv()
    validarDotEnv()
    orq = Orquestador(BOXS_CONTROLADOS)
    atexit.register(orq.parar)
    orq.ejecutar()

if __name__ == "__main__":
    main()