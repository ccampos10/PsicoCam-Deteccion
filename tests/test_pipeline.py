import multiprocessing as mp
from dotenv import load_dotenv
from src.Dominio.pipeline import Pipeline
from src.Dominio.startMediaMTX import MediaMTX

def main():
    load_dotenv()
    mediamtx = MediaMTX()
    detener = mp.Event()
    proceso = mp.Process(
        target=Pipeline.init,
        args=(1, "ccampos.pisis10@gmail.com", detener),
        name="BOX-1",
    )
    mediamtx.iniciarMediaMTX()
    try:
        proceso.start()
        proceso.join()
    except KeyboardInterrupt:
        print("Deteniendo el proceso del BOX-1...")
    finally:
        if proceso.is_alive():
            detener.set()
            proceso.join(timeout=6)
        if proceso.is_alive():
            proceso.terminate()
            proceso.join(timeout=2)
        mediamtx.detener()

    return 1 if proceso.exitcode is None else proceso.exitcode

if __name__ == "__main__":
    raise SystemExit(main())