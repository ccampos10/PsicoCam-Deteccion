"""Comprobacion manual QAG-08 / SCRUM-573: descubrimiento OBS puerto 4455 -> dict box->ip.
Uso sin red (mocks):
  python3 tests/probar_qag08.py
Uso con red real (requiere OBS con WebSocket 4455 y escena BOX-X en la misma LAN):
  python3 tests/probar_qag08.py --red 192.168.43.0/24 --password 'clave_obs'
"""
import argparse
import sys
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from Adaptadores.ObsAdaptador import ObsAdaptador
from Interfaces.IStreaming import IStreaming


def chequear_contrato():
    print("== 1. Contrato ==")
    print(f"IStreaming declara descubrirBoxes: {hasattr(IStreaming, 'descubrirBoxes')} (esperado False -> QAG-08 lo marca como hueco)")
    print(f"ObsAdaptador.descubrirBoxes existe: {hasattr(ObsAdaptador, 'descubrirBoxes')}")


def demo_con_mocks():
    print("\n== 2. Demo con mocks (sin red) ==")
    ad = ObsAdaptador(configuraciones={})
    abiertas = {"192.168.99.1", "192.168.99.2", "192.168.99.3"}  # .4 cerrada
    escenas = {
        "192.168.99.1": [{"sceneName": "BOX-1"}],
        "192.168.99.2": [{"sceneName": "box-2 "}],  # case-insensitive + strip
        "192.168.99.3": [{"sceneName": "Camara"}],  # sin BOX-X -> se ignora
    }

    def fake_puerto_abierto(ip, puerto, espera=0.5):
        return ip in abiertas

    def fake_reqclient(host, port, password, timeout):
        if host not in escenas:
            raise ConnectionError("no es OBS")
        cli = MagicMock()
        cli.get_scene_list.return_value.scenes = escenas[host]
        return cli

    with patch.object(ObsAdaptador, "_ObsAdaptador__puertoAbierto", staticmethod(fake_puerto_abierto)):
        with patch("Adaptadores.ObsAdaptador.obs.ReqClient", side_effect=fake_reqclient):
            boxes = ad.descubrirBoxes(red="192.168.99.0/29", puerto=4455, password="x")
    print(f"resultado: {boxes}")
    esperado = {1: "192.168.99.1", 2: "192.168.99.2"}
    print("OK mock (BOX-1/BOX-2 mapeados, Camara y .4 ignorados)" if boxes == esperado else f"FALLIDO mock, esperado {esperado}")


def casos_borde():
    print("\n== 3. Casos borde (sin red) ==")
    ad = ObsAdaptador(configuraciones={})
    print(f"red invalida -> {ad.descubrirBoxes(red='no-es-red')} (esperado {{}})")
    print(f"red gigante /16 -> {ad.descubrirBoxes(red='10.0.0.0/16')} (esperado {{}} por limite /22)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--red", default=None, help="Ej: 192.168.43.0/24 (omitir para solo mocks)")
    ap.add_argument("--puerto", type=int, default=4455)
    ap.add_argument("--password", default=None)
    args = ap.parse_args()

    chequear_contrato()
    demo_con_mocks()
    casos_borde()

    print("\n== Nota ==")
    print("QAG-08 solo pasa a VERIFICADO si el modo --red devuelve el dict box->ip en la red clinica.")
    if args.red:
        print("\n== 4. Escaneo real ==")
        ad = ObsAdaptador(configuraciones={})
        t0 = time.perf_counter()
        boxes = ad.descubrirBoxes(red=args.red, puerto=args.puerto, password=args.password)
        dt = time.perf_counter() - t0
        print(f"red={args.red} puerto={args.puerto} -> {boxes} en {dt:.1f}s")
        print("Criterio: cada OBS con escena BOX-X aparece como {nBox: ip}; puerto cerrado / sin escena se ignora.")


if __name__ == "__main__":
    raise SystemExit(main())
