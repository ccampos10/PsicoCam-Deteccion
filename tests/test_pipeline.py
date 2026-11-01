from dotenv import load_dotenv
from src.Dominio.pipeline import Pipeline

def main():
    load_dotenv()
    pl = Pipeline(1, "test@test.cl", None)
    pl.start()


if __name__ == "__main__":
    main()