from dotenv import load_dotenv
from src.Dominio.pipeline import Pipeline
from src.Dominio.startMediaMTX import MediaMTX
import atexit
import os

mediamtx = None
pl = None

def det():
    print("Det ejecutado")
    try:
        if pl is not None:
            pl.stop()
    finally:
        if mediamtx is not None and mediamtx.estaEnEjecucion:
            mediamtx.detener()

def main():
    global mediamtx, pl
    load_dotenv()
    atexit.register(det)
    pl = Pipeline(1, "ccampos.pisis10@gmail.com", None)
    iniciar_mediamtx = os.getenv("INICIAR_MEDIAMTX", "true").strip().lower()
    if iniciar_mediamtx in ("true", "1", "yes"):
        mediamtx = MediaMTX()
        mediamtx.iniciarMediaMTX()
    else:
        print("[PRUEBA] Usando MediaMTX externo; esta prueba no lo iniciará ni detendrá.")
    pl.start()

if __name__ == "__main__":
    main()
