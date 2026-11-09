import os

from src.entidades.ConfiguracionCorreo import ConfiguracionCorreo

def cargarConfiguracionCorreo():
    host = os.getenv("SMTP_HOST")
    usuario = os.getenv("SMTP_USER")
    password = os.getenv("SMTP_PASSWORD")
    if not (host and usuario and password):
        raise Exception("Datos del modulo de correo SMTP no configurados")
    return ConfiguracionCorreo(
        host=host,
        puerto=int(os.getenv("SMTP_PORT", "587")),
        usuario=usuario,
        password=password,
        remitente=os.getenv("SMTP_FROM") or usuario,
    )