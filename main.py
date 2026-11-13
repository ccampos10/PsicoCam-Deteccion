import atexit
import os
from dotenv import load_dotenv
from src.Dominio.orquestador import Orquestador
from src.Adaptadores.scrapingSMILE import ScrapingSMILE
from src.Dominio.debug import Debug

# Box -1 corresponde a la sala espejo.
BOXS_CONTROLADOS = [-1, 1, 2, 3, 4, 5]
VERBOSE = True


def cargarBoxesControlados(valor: str = None) -> list[int]:
    """Obtiene los espacios habilitados por el instalador.

    ``PSICOCAM_BOXES`` acepta identificadores separados por coma. Se conserva el
    orden y se eliminan duplicados para evitar iniciar dos procesos para un mismo
    box.
    """
    texto = valor if valor is not None else os.getenv("PSICOCAM_BOXES")
    if texto is None or not texto.strip():
        return list(BOXS_CONTROLADOS)

    boxes = []
    for elemento in texto.split(","):
        elemento = elemento.strip()
        if not elemento:
            continue
        try:
            n_box = int(elemento)
        except ValueError as error:
            raise ValueError(
                f"PSICOCAM_BOXES contiene un identificador invalido: '{elemento}'."
            ) from error
        if n_box not in boxes:
            boxes.append(n_box)

    if not boxes:
        raise ValueError("PSICOCAM_BOXES no contiene ningun box valido.")
    return boxes

def validarDotEnv():
    return

def main():
    load_dotenv()
    validarDotEnv()
    try:
        erpTest = os.getenv("SMILE_TEST", "false").lower() == "true"
        orq = Orquestador(
            cargarBoxesControlados(),
            adaptador_clinico=ScrapingSMILE() if not erpTest else None,
        )
        atexit.register(orq.parar)
        orq.ejecutar()
    except Exception as e:
        Debug.info("Main", f"Ocurrió un error inesperado en el proceso principal: {str(e)}", Debug.erro())

if __name__ == "__main__":
    main()
