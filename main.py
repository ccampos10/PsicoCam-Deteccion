import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

# Prueba del web socket de OBS

# from dotenv import load_dotenv
# from Adaptadores.ObsAdaptador import ObsAdaptador
# from entidades.ConfiguracionBoxOBS import ConfiguracionBoxOBS

# load_dotenv()

# configuraciones = {
#     1: ConfiguracionBoxOBS(
#         nBox=1,
#         host=os.getenv("OBS_BOX1_HOST"),
#         puerto=int(os.getenv("OBS_BOX1_PUERTO")),
#         password=os.getenv("OBS_BOX1_PASSWORD"),
#     ),
# }

# adaptador = ObsAdaptador(configuraciones)
# exito = adaptador.iniciar(1)
# print(f"Transmision iniciada: {exito}")

# input("Presiona Enter para detener...")
# adaptador.detener(1)