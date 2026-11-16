import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage

from src.Interfaces.INotificacion import INotificacion
from src.Interfaces.IRegistroBitacora import IRegistroBitacora
from src.entidades.Alerta import Alerta, CategoriaAlerta, NivelAlerta
from src.entidades.ConfiguracionCorreo import ConfiguracionCorreo
from src.entidades.SystemInfo import SystemInfo, NivelError

ESTILO_NIVEL = {
    NivelAlerta.ALTO: ("#d9534f", "#ffffff", "🔴", "ALTA"),
    NivelAlerta.MEDIO: ("#f2c94c", "#173445", "🟡", "MEDIA"),
    NivelAlerta.BAJO: ("#44c58a", "#173445", "🟢", "BAJA"),
}

NOMBRE_CATEGORIA = {
    CategoriaAlerta.RS: "Riesgo suicida (RS)",
    CategoriaAlerta.VD: "Vulneración de derechos (VD)",
}


class CorreoAdaptador(INotificacion):
    """Envia la alerta por correo al supervisor del box. El correo identifica la
    gravedad de un vistazo (color y simbolo) y no incluye datos personales."""

    def __init__(self, configuracion: ConfiguracionCorreo, registroBitacora: IRegistroBitacora = None):
        self.__configuracion = configuracion
        self.__registroBitacora = registroBitacora

    def send(self, alerta: Alerta) -> bool:
        destinatario = alerta.supervisor
        if not destinatario or "@" not in destinatario:
            self.__registrarError(f"La alerta del Box {alerta.nBox} no tiene un correo de supervisor válido", NivelError.ADVERTENCIA)
            return False

        if self.__configuracion is None:
            self.__registrarError("No hay configuración SMTP (SMTP_HOST, SMTP_USER, SMTP_PASSWORD)", NivelError.GRAVE)
            return False

        try:
            mensaje = self.__armarMensaje(alerta, destinatario)
            self.__enviar(mensaje)
            return True
        except (smtplib.SMTPException, OSError) as error:
            self.__registrarError(f"No se pudo enviar el correo de la alerta del Box {alerta.nBox}: {error}", NivelError.GRAVE)
            return False

    def __armarMensaje(self, alerta: Alerta, destinatario: str) -> EmailMessage:
        color, colorTexto, simbolo, etiqueta = ESTILO_NIVEL[alerta.nivel]
        categoria = NOMBRE_CATEGORIA[alerta.categoria]
        hora = alerta.fecha.strftime("%d-%m-%Y %H:%M")

        mensaje = EmailMessage()
        mensaje["Subject"] = f"{simbolo} Urgencia {etiqueta} - {alerta.categoria.value} en Box {alerta.nBox}"
        mensaje["From"] = self.__configuracion.remitente
        mensaje["To"] = destinatario

        mensaje.set_content(
            f"{simbolo} URGENCIA {etiqueta}\n"
            f"{alerta.toMensaje}\n\n"
            f"Box: {alerta.nBox}\nTipo: {categoria}\nHora: {hora}\n"
        )
        mensaje.add_alternative(f"""\
<html><body style="font-family:Arial,sans-serif;margin:0;padding:16px;background:#f5f8fb;">
  <div style="max-width:480px;margin:auto;background:#ffffff;border:1px solid #e4eaf1;border-radius:8px;overflow:hidden;">
    <div style="background:{color};color:{colorTexto};padding:20px;text-align:center;">
      <div style="font-size:36px;">{simbolo}</div>
      <div style="font-size:22px;font-weight:bold;">URGENCIA {etiqueta}</div>
    </div>
    <table style="width:100%;padding:16px;font-size:15px;color:#173445;">
      <tr><td><b>Box</b></td><td>{alerta.nBox}</td></tr>
      <tr><td><b>Tipo</b></td><td>{categoria}</td></tr>
      <tr><td><b>Hora</b></td><td>{hora}</td></tr>
    </table>
    <div style="padding:0 16px 16px;font-size:12px;color:#6e8794;">
      Alerta generada automáticamente por PsicoCam. Revísala en el sistema y clasifícala.
    </div>
  </div>
</body></html>""", subtype="html")
        return mensaje

    def __enviar(self, mensaje: EmailMessage):
        config = self.__configuracion
        contexto = ssl.create_default_context()
        if config.puerto == 465:
            with smtplib.SMTP_SSL(config.host, config.puerto, context=contexto, timeout=10) as servidor:
                servidor.login(config.usuario, config.password)
                servidor.send_message(mensaje)
        else:
            with smtplib.SMTP(config.host, config.puerto, timeout=10) as servidor:
                servidor.starttls(context=contexto)
                servidor.login(config.usuario, config.password)
                servidor.send_message(mensaje)

    def __registrarError(self, descripcion: str, nivel: NivelError):
        error = SystemInfo(descripcion, nivel, datetime.now())
        if self.__registroBitacora:
            try:
                self.__registroBitacora.registrar(error)
            except Exception as e:
                print(f"[BITACORA-ERROR] {descripcion}; Error al registrar: {str(e)}")
        else:
            print(f"[BITACORA-PENDIENTE] {error.toJSON}")