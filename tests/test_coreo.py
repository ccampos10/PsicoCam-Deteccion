
import os
import requests

import base64
import json

TENANT_ID = "xxxxxxxxxxxxxxxxxxxxxxxxx"
CLIENT_ID = "xxxxxxxxxxxxxxxxxxxxxxxxx"
CLIENT_SECRET = "xxxxxxxxxxxxxxxxxxxxxxxxx"
SENDER_EMAIL = "example@dominio.cl"

# ========================================================================================================
# =                                                                                                      =
# =         !!!!Esto todavia no funciona, necesitamos que nos den las claves y tokens!!!!                =
# =                                                                                                      =
# ========================================================================================================

# 1. Obtener un token OAuth 2.0
token_url = (
    f"https://login.microsoftonline.com/"
    f"{TENANT_ID}/oauth2/v2.0/token"
)

token_response = requests.post(
    token_url,
    data={
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "scope": "https://graph.microsoft.com/.default",
        "grant_type": "client_credentials",
    },
    timeout=30,
)

print("HTTP status:", token_response.status_code)
print("Respuesta:", token_response.text)

token_response.raise_for_status()

token_data = token_response.json()
access_token = token_data["access_token"]

print("Token generado correctamente.")
print("Tipo:", token_data.get("token_type"))
print("Expira en:", token_data.get("expires_in"), "segundos")
print("Token presente:", bool(access_token))

# 2. Preparar el correo
email_data = {
    "message": {
        "subject": "Prueba de notificación",
        "body": {
            "contentType": "Text",
            "content": "Este correo fue enviado mediante Microsoft Graph API.",
        },
        "toRecipients": [
            {
                "emailAddress": {
                    "address": "ccampos.pisis10@gmail.com"
                }
            }
        ],
    },
    "saveToSentItems": True,
}

payload = access_token.split(".")[1]
payload += "=" * (-len(payload) % 4)

claims = json.loads(
    base64.urlsafe_b64decode(payload)
)

print("Audiencia:", claims.get("aud"))
print("Roles:", claims.get("roles"))
print("Tenant:", claims.get("tid"))

# # 3. Enviar desde el buzón institucional
# send_url = (
#     "https://graph.microsoft.com/v1.0/users/"
#     f"{SENDER_EMAIL}/sendMail"
# )

# response = requests.post(
#     send_url,
#     headers={
#         "Authorization": f"Bearer {access_token}",
#         "Content-Type": "application/json",
#     },
#     json=email_data,
#     timeout=30,
# )

# if response.status_code == 202:
#     print("Solicitud de envío aceptada por Microsoft Graph.")
# else:
#     print(response.status_code, response.text)
#     response.raise_for_status()
