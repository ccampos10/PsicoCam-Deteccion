from dotenv import load_dotenv
from src.Dominio.pipeline import Pipeline
from src.Dominio.startMediaMTX import MediaMTX
import atexit

mediamtx = None
pl = None

def det():
    print("Det ejecutado")
    mediamtx.detener()
    pl.stop()

def main():
    global mediamtx, pl
    load_dotenv()
    atexit.register(det)
    mediamtx = MediaMTX()
    pl = Pipeline(1, "ccampos.pisis10@gmail.com", None)
    mediamtx.iniciarMediaMTX()
    pl.start()

if __name__ == "__main__":
    main()