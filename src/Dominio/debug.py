import os

class Debug:

    @staticmethod
    def error():
        return "\033[38;5;9m"
    
    @staticmethod
    def warning():
        return "\033[38;5;11m"
    
    @staticmethod
    def success():
        return "\033[38;5;10m"

    @staticmethod
    def information():
        return "\033[38;5;8m"

    @staticmethod
    def info(modulo: str, mensaje: any, level: str = None, onlyOnVerbose: bool = True):
        if not Debug.isVerbose() and onlyOnVerbose:
            return
        if not level:
            level = Debug.information()
        if isinstance(mensaje, str):
            print(f"\033[1m{level}[{modulo.upper()}]\033[0m",mensaje)
        else:
            print(f"\033[1m{level}[{modulo.upper()}]\033[0m dice:")
            print(mensaje)

    @staticmethod
    def print(mensaje: any, level: str = None, onlyOnVerbose: bool = True):
        if not Debug.isVerbose() and onlyOnVerbose:
            return
        print("\033[1m", level or '', mensaje,"\033[0m",sep='')

    @staticmethod
    def head(content: str, largo: int = None, onlyOnVerbose: bool = True):
        if not Debug.isVerbose() and onlyOnVerbose:
            return
        lar = largo or len(content)
        print('='*(lar+12))
        print(' '*6, content,' '*6, sep='')
        print('='*(lar+12))
    
    @staticmethod
    def isVerbose() -> bool:
        return os.getenv("VERBOSE", "False").lower() == "true"