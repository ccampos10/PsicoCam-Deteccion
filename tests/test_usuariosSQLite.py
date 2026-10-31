from src.Adaptadores.usuariosSQLite import UsuariosSQLite
from dotenv import load_dotenv

load_dotenv()

usr = UsuariosSQLite()

res = usr.obtenerCorreo("Administrador PsicoCam")
print(res)