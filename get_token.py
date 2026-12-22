"""
╔══════════════════════════════════════════════════════════════════════╗
║        CONFIGURACIÓN INICIAL DE TOKENS - MERCADO LIBRE              ║
║                                                                      ║
║  Ejecuta este script UNA SOLA VEZ para obtener el refresh_token.    ║
║  Después, ml_client.py renueva el access_token automáticamente.     ║
║                                                                      ║
║  Uso:                                                                ║
║    python get_token.py                                               ║
╚══════════════════════════════════════════════════════════════════════╝
"""

import os
import sys
import webbrowser
import urllib.parse
from pathlib import Path
import httpx
from dotenv import load_dotenv, set_key

# ── Configuración ─────────────────────────────────────────────────────────────

ENV_PATH     = Path(__file__).parent / ".env"
REDIRECT_URI = "https://www.google.com"
ML_AUTH_URL  = "https://auth.mercadolibre.com.co/authorization"
ML_TOKEN_URL = "https://api.mercadolibre.com/oauth/token"

load_dotenv(ENV_PATH)

APP_ID     = os.getenv("ML_APP_ID", "").strip()
SECRET_KEY = os.getenv("ML_SECRET_KEY", "").strip()

# ── Validar credenciales ──────────────────────────────────────────────────────

if not APP_ID or APP_ID == "AQUI_TU_APP_ID":
    print("\n❌  ERROR: ML_APP_ID no está configurado en el .env")
    print("   → Ve a https://developers.mercadolibre.com.co")
    print("   → Entra a tu app → Credenciales → copia el App ID\n")
    sys.exit(1)

if not SECRET_KEY or SECRET_KEY == "AQUI_TU_SECRET_KEY":
    print("\n❌  ERROR: ML_SECRET_KEY no está configurado en el .env")
    print("   → Ve a https://developers.mercadolibre.com.co")
    print("   → Entra a tu app → Credenciales → copia el Client Secret\n")
    sys.exit(1)

# ── Flujo principal ───────────────────────────────────────────────────────────

def extraer_codigo(url_completa: str) -> str:
    """Extrae el parámetro 'code' de la URL de redirección."""
    parsed = urllib.parse.urlparse(url_completa)
    params = urllib.parse.parse_qs(parsed.query)
    if "code" not in params:
        raise ValueError(
            "No se encontró el parámetro 'code' en la URL.\n"
            "Asegúrate de pegar la URL completa de la barra del navegador."
        )
    return params["code"][0]


def main():
    # 1. Construir URL de autorización
    auth_params = {
        "response_type": "code",
        "client_id":     APP_ID,
        "redirect_uri":  REDIRECT_URI,
    }
    auth_url = f"{ML_AUTH_URL}?{urllib.parse.urlencode(auth_params)}"

    print("\n" + "═" * 62)
    print("  CONFIGURACIÓN INICIAL DE TOKENS — MERCADO LIBRE")
    print("═" * 62)

    # 2. Abrir navegador
    print("\n🌐  Abriendo el navegador para que autorices la aplicación...")
    print("    (Si no se abre solo, copia y pega esta URL en tu navegador)")
    print(f"\n    {auth_url}\n")
    webbrowser.open(auth_url)

    # 3. Instrucciones para el usuario
    print("─" * 62)
    print("  📋  PASOS A SEGUIR EN EL NAVEGADOR:")
    print()
    print("  1. Inicia sesión con tu cuenta de Mercado Libre")
    print("  2. Haz clic en 'Permitir' para autorizar la aplicación")
    print("  3. Serás redirigido a google.com — la página puede")
    print("     mostrar un error, eso es NORMAL ✅")
    print("  4. Copia la URL COMPLETA de la barra del navegador")
    print("     (empieza con: https://www.google.com/?code=...)")
    print("─" * 62)

    # 4. Pedir la URL al usuario
    url_pegada = input("\n  📌  Pega aquí la URL completa y presiona ENTER:\n  > ").strip()

    if not url_pegada:
        print("\n❌  No pegaste ninguna URL. Intenta de nuevo.")
        sys.exit(1)

    # 5. Extraer el código
    try:
        code = extraer_codigo(url_pegada)
    except ValueError as e:
        print(f"\n❌  {e}")
        sys.exit(1)

    print("\n✅  Código de autorización obtenido.")

    # 6. Intercambiar código por tokens
    print("🔄  Obteniendo tokens de Mercado Libre...")
    with httpx.Client(timeout=30) as client:
        r = client.post(
            ML_TOKEN_URL,
            data={
                "grant_type":    "authorization_code",
                "client_id":     APP_ID,
                "client_secret": SECRET_KEY,
                "code":          code,
                "redirect_uri":  REDIRECT_URI,
            },
        )

    if r.status_code != 200:
        print(f"\n❌  Error al obtener tokens: {r.status_code}")
        print(f"    Detalle: {r.text}")
        sys.exit(1)

    tokens = r.json()
    access_token  = tokens["access_token"]
    refresh_token = tokens["refresh_token"]

    # 7. Guardar tokens en el .env
    set_key(str(ENV_PATH), "ML_ACCESS_TOKEN",  access_token)
    set_key(str(ENV_PATH), "ML_REFRESH_TOKEN", refresh_token)

    print("\n" + "═" * 62)
    print("  ✅  TOKENS GUARDADOS EXITOSAMENTE EN .env")
    print("═" * 62)
    print(f"  ML_ACCESS_TOKEN  = {access_token[:40]}...")
    print(f"  ML_REFRESH_TOKEN = {refresh_token[:40]}...")
    print()
    print("  ✔  A partir de ahora el token se renueva automáticamente.")
    print("  ✔  No necesitas ejecutar este script de nuevo.\n")


if __name__ == "__main__":
    main()
