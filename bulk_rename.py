"""
╔══════════════════════════════════════════════════════════════════════╗
║        RENOMBRADO MASIVO DE PUBLICACIONES - MERCADO LIBRE           ║
║                                                                      ║
║  Genera títulos técnicos y específicos usando Groq AI (gratis).     ║
║  Usa scroll para paginar más allá de 1000 publicaciones.            ║
║                                                                      ║
║  Uso:                                                                ║
║    python bulk_rename.py                      → procesa todas       ║
║    python bulk_rename.py --limite 500         → solo 500            ║
║    python bulk_rename.py --dry-run            → solo muestra cambios║
║    python bulk_rename.py --sin-ia             → muestra sin cambiar ║
║    python bulk_rename.py --reset-log          → empieza de cero     ║
╚══════════════════════════════════════════════════════════════════════╝
"""

import os
import re
import json
import time
import argparse
import httpx
from pathlib import Path
from dotenv import load_dotenv, set_key

# ── Configuración ─────────────────────────────────────────────────────────────

ENV_PATH = Path(__file__).parent / ".env"
load_dotenv(ENV_PATH)

ML_API        = "https://api.mercadolibre.com"
ACCESS_TOKEN  = os.getenv("ML_ACCESS_TOKEN",  "").strip("'\"")
SELLER_ID     = os.getenv("ML_SELLER_ID",     "").strip("'\"")
APP_ID        = os.getenv("ML_APP_ID",        "").strip("'\"")
SECRET_KEY    = os.getenv("ML_SECRET_KEY",    "").strip("'\"")
REFRESH_TOKEN = os.getenv("ML_REFRESH_TOKEN", "").strip("'\"")
GROQ_KEY      = os.getenv("GROQ_API_KEY",     "").strip("'\"")

LOTE_ML        = 50
LOTE_GROQ      = 20
PAUSA_ML       = 0.3
PAUSA_GROQ     = 1.0
MAX_REINTENTOS = 3

LOG_FILE = Path(__file__).parent / "bulk_rename_log.json"

OK   = "\033[92m✅\033[0m"
ERR  = "\033[91m❌\033[0m"
WARN = "\033[93m⚠️ \033[0m"
INFO = "\033[94mℹ️ \033[0m"


# ── Auth ML ───────────────────────────────────────────────────────────────────

def refresh_ml_token() -> None:
    global ACCESS_TOKEN, REFRESH_TOKEN
    print(f"{INFO} Renovando token de ML...")
    r = httpx.post(
        "https://api.mercadolibre.com/oauth/token",
        data={
            "grant_type":    "refresh_token",
            "client_id":     APP_ID,
            "client_secret": SECRET_KEY,
            "refresh_token": REFRESH_TOKEN,
        },
        timeout=30,
    )
    r.raise_for_status()
    tokens = r.json()
    ACCESS_TOKEN  = tokens["access_token"]
    REFRESH_TOKEN = tokens.get("refresh_token", REFRESH_TOKEN)
    set_key(str(ENV_PATH), "ML_ACCESS_TOKEN",  ACCESS_TOKEN)
    set_key(str(ENV_PATH), "ML_REFRESH_TOKEN", REFRESH_TOKEN)
    print(f"{OK} Token renovado.")


def ml_headers() -> dict:
    return {
        "Authorization": f"Bearer {ACCESS_TOKEN}",
        "Content-Type":  "application/json",
    }


def ml_get(path: str, params: dict = None, retry: bool = True) -> dict:
    r = httpx.get(f"{ML_API}{path}", headers=ml_headers(), params=params, timeout=30)
    if r.status_code == 401 and retry:
        refresh_ml_token()
        return ml_get(path, params, retry=False)
    r.raise_for_status()
    return r.json()


def ml_put(path: str, body: dict, retry: bool = True) -> dict:
    r = httpx.put(f"{ML_API}{path}", headers=ml_headers(), json=body, timeout=30)
    if r.status_code == 401 and retry:
        refresh_ml_token()
        return ml_put(path, body, retry=False)
    if r.status_code == 400:
        return {"error": f"400 - {r.text}"}
    r.raise_for_status()
    return r.json()


# ── Publicaciones ML con scroll ───────────────────────────────────────────────

def traer_publicaciones_scroll(scroll_id: str = None) -> tuple[list, str | None]:
    """
    Usa scroll de ML para paginar sin límite de offset.
    Retorna (lista_publicaciones, nuevo_scroll_id).
    Si nuevo_scroll_id es None, no hay más páginas.
    """
    params = {"limit": LOTE_ML, "search_type": "scan"}
    if scroll_id:
        params["scroll_id"] = scroll_id

    data      = ml_get(f"/users/{SELLER_ID}/items/search", params=params)
    ids       = data.get("results", [])
    nuevo_sid = data.get("scroll_id", None)

    if not ids:
        return [], None

    pubs = []
    for i in range(0, len(ids), 20):
        batch      = ids[i:i+20]
        items_data = ml_get("/items", params={"ids": ",".join(batch)})
        for item in items_data:
            body   = item.get("body", {})
            iid    = body.get("id")
            titulo = body.get("title", "")
            if iid and titulo:
                pubs.append({"item_id": iid, "titulo": titulo})

    return pubs, nuevo_sid


# ── Generación de títulos con Groq ────────────────────────────────────────────

PROMPT_SISTEMA = """Eres un experto en SEO para Mercado Libre Colombia.
Tu tarea es reordenar y optimizar títulos de productos para que aparezcan primero en búsquedas.

REGLAS ESTRICTAS:
- CONSERVA TODAS las palabras clave del título original, no elimines información
- REORDENA las palabras para que las más buscadas queden primero
- Orden ideal: [Tipo de producto] [Característica principal] [Material/Tecnología] [Uso/Beneficio]
- Puedes reemplazar sinónimos si la palabra alternativa es más buscada en ML (ej: "Extensión" → "Regleta")
- Máximo 60 caracteres — si el original tiene más, elimina SOLO artículos y preposiciones innecesarias (de, con, para, y, a, el, la)
- Sin marcas desconocidas ni modelos genéricos sin valor de búsqueda
- Sin palabras vacías: Premium, Ideal, Perfecto, Excelente, Increíble
- Sin signos de exclamación ni emojis
- NUNCA cortes una palabra a la mitad
- Responde ÚNICAMENTE con JSON válido, sin explicaciones ni markdown

Ejemplos de reordenamiento correcto:
Original : "Tapete Antifatiga Cocina Lavable Confort Pies Antideslizante"
Optimizado: "Tapete Cocina Antifatiga Antideslizante Lavable Impermeable"  ← mismas palabras, mejor orden

Original : "Soporte Doble Monitor Brazo Articulado Giratorio Escritorio"
Optimizado: "Soporte Monitor Doble Brazo Articulado Giratorio Escritorio"  ← Monitor antes de Doble

Original : "Cojín Ergonómico Gel Espuma Memoria Alivio Lumbar Oficina"
Optimizado: "Cojín Lumbar Ergonómico Gel Espuma Memoria Alivio Oficina"    ← Lumbar es más buscado

Formato de respuesta:
{"MCO123456": "Nuevo titulo del producto aqui", "MCO789012": "Otro titulo aqui"}"""


def generar_titulos_groq(publicaciones: list[dict]) -> dict:
    """Envía un lote a Groq y retorna {item_id: nuevo_titulo}."""
    if not GROQ_KEY:
        return {}

    lista = "\n".join(
        f"[{p['item_id']}] {p['titulo']}"
        for p in publicaciones
    )

    for intento in range(MAX_REINTENTOS):
        try:
            r = httpx.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {GROQ_KEY}",
                    "Content-Type":  "application/json",
                },
                json={
                    "model":       "llama-3.3-70b-versatile",
                    "max_tokens":  2048,
                    "temperature": 0.2,
                    "messages": [
                        {"role": "system", "content": PROMPT_SISTEMA},
                        {"role": "user",   "content": f"Mejora estos títulos:\n\n{lista}"},
                    ],
                },
                timeout=60,
            )
            r.raise_for_status()
            texto = r.json()["choices"][0]["message"]["content"].strip()

            if texto.startswith("```"):
                texto = texto.split("```")[1]
                if texto.startswith("json"):
                    texto = texto[4:]
                texto = texto.strip()

            return json.loads(texto)

        except json.JSONDecodeError as e:
            print(f"   {WARN} Groq devolvió JSON inválido (intento {intento+1}): {e}")
        except Exception as e:
            print(f"   {WARN} Error llamando Groq (intento {intento+1}): {e}")
            if hasattr(e, 'response') and e.response is not None:
                detalle = e.response.text[:300]
                print(f"   {WARN} Detalle: {detalle}")
                if '429' in str(e) or 'Rate limit' in detalle:
                    match  = re.search(r'try again in (\d+)m', detalle)
                    espera = int(match.group(1)) * 60 + 30 if match else 660
                    print(f"   {INFO} Límite Groq alcanzado. Esperando {espera//60} min {espera%60} seg...")
                    time.sleep(espera)
                    continue
            time.sleep(2)

    return {}


# ── Log de progreso ───────────────────────────────────────────────────────────

def cargar_log() -> dict:
    if LOG_FILE.exists():
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"procesados": [], "errores": [], "total_actualizados": 0, "scroll_id": None}


def guardar_log(log: dict) -> None:
    with open(LOG_FILE, "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=2)


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Renombrado masivo de publicaciones ML con Groq AI")
    parser.add_argument("--limite",    type=int, default=500, help="Máximo de productos a procesar (default: 500)")
    parser.add_argument("--dry-run",   action="store_true",   help="Solo muestra los cambios, no edita nada")
    parser.add_argument("--sin-ia",    action="store_true",   help="Lista publicaciones sin generar títulos")
    parser.add_argument("--reset-log", action="store_true",   help="Borra el log de progreso y empieza de cero")
    args = parser.parse_args()

    print(f"\n{'═'*62}")
    print(f"  RENOMBRADO MASIVO ML — {'DRY RUN' if args.dry_run else 'MODO REAL'}")
    print(f"{'═'*62}")
    print(f"  Límite      : {args.limite} productos")
    print(f"  Groq AI     : {'✅ Activo' if GROQ_KEY and not args.sin_ia else '❌ Desactivado'}")
    print(f"{'═'*62}\n")

    if not SELLER_ID or not ACCESS_TOKEN:
        print(f"{ERR} Faltan ML_SELLER_ID o ML_ACCESS_TOKEN en el .env")
        return

    if not GROQ_KEY and not args.sin_ia:
        print(f"{ERR} Falta GROQ_API_KEY en el .env")
        return

    if args.reset_log:
        LOG_FILE.unlink(missing_ok=True)
        print(f"{INFO} Log reseteado.\n")

    log           = cargar_log()
    ya_procesados = set(log["procesados"])
    scroll_id     = log.get("scroll_id", None)

    print(f"{INFO} Ya procesados en sesiones anteriores: {len(ya_procesados)}")
    print(f"{INFO} Continuando desde scroll_id: {'(inicio)' if not scroll_id else scroll_id[:30]+'...'}\n")

    total_procesado = 0
    total_sesion    = 0

    while total_procesado < args.limite:
        print(f"{'─'*62}")
        print(f"  📦 Trayendo publicaciones...")

        pubs, nuevo_scroll_id = traer_publicaciones_scroll(scroll_id)

        if not pubs:
            print(f"\n{OK} Todas las publicaciones procesadas.")
            log["scroll_id"] = None
            guardar_log(log)
            break

        print(f"  Lote recibido: {len(pubs)} | Procesados total: {len(ya_procesados):,}")

        pubs_nuevas = [p for p in pubs if p["item_id"] not in ya_procesados]
        print(f"  Nuevas a procesar: {len(pubs_nuevas)}\n")

        # Guardar scroll_id para poder reanudar
        scroll_id        = nuevo_scroll_id
        log["scroll_id"] = scroll_id
        guardar_log(log)

        if not pubs_nuevas:
            total_procesado += len(pubs)
            continue

        restante    = args.limite - total_procesado
        pubs_nuevas = pubs_nuevas[:restante]

        for i in range(0, len(pubs_nuevas), LOTE_GROQ):
            sub = pubs_nuevas[i:i + LOTE_GROQ]
            print(f"  🤖 Groq generando títulos para {len(sub)} productos...")

            if args.sin_ia:
                nuevos_titulos = {}
                for p in sub:
                    print(f"     [{p['item_id']}] {p['titulo']}")
            else:
                nuevos_titulos = generar_titulos_groq(sub)
                time.sleep(PAUSA_GROQ)

            if not nuevos_titulos and not args.sin_ia:
                print(f"  {WARN} Groq no devolvió títulos, saltando sub-lote.")
                continue

            actualizados_lote = 0
            for pub in sub:
                iid   = pub["item_id"]
                nuevo = nuevos_titulos.get(iid, "").strip()

                if not nuevo:
                    print(f"     {WARN} {iid}: sin título generado")
                    continue

                if len(nuevo) > 60:
                    print(f"     {WARN} {iid}: título muy largo ({len(nuevo)} chars), se omite -> '{nuevo}'")
                    log["errores"].append({"item_id": iid, "titulo_nuevo": nuevo, "error": f"Título muy largo: {len(nuevo)} chars"})
                    continue

                if args.dry_run:
                    print(f"     🔍 {iid}:")
                    print(f"        Antes  : {pub['titulo']}")
                    print(f"        Después: {nuevo}")
                    ya_procesados.add(iid)
                    total_sesion += 1
                    continue

                try:
                    res = ml_put(f"/items/{iid}", {"title": nuevo})
                    if "error" in res:
                        print(f"     {ERR} {iid}: {res['error'][:80]}")
                        log["errores"].append({"item_id": iid, "titulo_nuevo": nuevo, "error": res["error"]})
                    else:
                        print(f"     {OK} {iid}: {nuevo}")
                        ya_procesados.add(iid)
                        log["procesados"].append(iid)
                        log["total_actualizados"] += 1
                        total_sesion      += 1
                        actualizados_lote += 1
                except Exception as e:
                    print(f"     {ERR} {iid}: {e}")
                    log["errores"].append({"item_id": iid, "error": str(e)})

                time.sleep(PAUSA_ML)

            guardar_log(log)
            print(f"\n  📊 Lote: {actualizados_lote} actualizados | Sesión total: {total_sesion}\n")

        total_procesado += len(pubs)

        if not nuevo_scroll_id:
            print(f"\n{OK} Fin del catálogo.")
            break

    print(f"\n{'═'*62}")
    print(f"  RESUMEN FINAL")
    print(f"{'═'*62}")
    print(f"  Actualizados esta sesión : {total_sesion}")
    print(f"  Total histórico          : {log['total_actualizados']}")
    print(f"  Errores                  : {len(log['errores'])}")
    print(f"  Log guardado en          : {LOG_FILE}")
    print(f"{'═'*62}\n")


if __name__ == "__main__":
    main()
