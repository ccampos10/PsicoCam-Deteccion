"""Prueba manual QAG-05: envio correo alerta <30s con gravedad identificable.
To fijo: lilla51@ethereal.email
From: sale de SMTP_USER/SMTP_FROM (.env via cargarConfiguracionCorreo).
Uso (sin commitear el .env):
  cd /home/maxi/Programs/PsicoCam-Deteccion
  export SMTP_HOST=smtp.ethereal.email SMTP_PORT=587 SMTP_USER=... SMTP_PASSWORD=...
  python3 tests/probar_qag05.py
"""
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

DESTINATARIO = "lilla51@ethereal.email"  # <-- To de prueba

from entidades.Alerta import Alerta, CategoriaAlerta, NivelAlerta
from Adaptadores.CorreoAdaptador import CorreoAdaptador
from Dominio.configuracionCorreo import cargarConfiguracionCorreo


def main():
    cfg = cargarConfiguracionCorreo()
    if cfg is None:
        print("FAIL: sin config SMTP (SMTP_HOST/SMTP_USER/SMTP_PASSWORD vacios). Exportalos antes.")
        return 1
    print(f"From={cfg.remitente} via {cfg.host}:{cfg.puerto} -> To={DESTINATARIO}")

    ad = CorreoAdaptador(cfg)
    for nivel in (NivelAlerta.ALTO, NivelAlerta.MEDIO, NivelAlerta.BAJO):
        alerta = Alerta(datetime.now(), 1, CategoriaAlerta.RS, nivel, DESTINATARIO, "fragmento prueba QAG-05")
        t0 = time.perf_counter()
        ok = ad.send(alerta)
        dt = time.perf_counter() - t0
        estado = "OK" if (ok and dt < 30) else "FALLIDO"
        print(f"[{estado}] nivel={nivel.value} send={ok} tiempo={dt:.1f}s (exige True y <30s)")

    # Evidencia bug E02: pipeline instancia la interfaz abstracta
    try:
        from Interfaces.INotificacion import INotificacion
        INotificacion()
        print("E02 no reproducido (raro)")
    except TypeError as e:
        print(f"E02 reproducido: pipeline.py:94 hace INotificacion() -> TypeError: {e}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
