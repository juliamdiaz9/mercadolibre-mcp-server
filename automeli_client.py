"""
Cliente de Automeli via automatización de navegador con Playwright.
Automeli no tiene API pública, así que se interactúa directamente
con su interfaz web usando un navegador controlado (headless).

Usa un perfil de navegador PERSISTENTE que preserva cookies, localStorage
e IndexedDB completos — necesario para autenticación via Google SSO.

Requisito: pip install playwright && playwright install chromium
"""

import asyncio
import json
import os
import shutil
from typing import Optional
from playwright.async_api import async_playwright, Page, BrowserContext

AUTOMELI_URL = "https://app.automeli.com"


class AutomeliClient:
    def __init__(self, email: str = "", password: str = ""):
        self.email = email
        self.password = password
        self._context = None
        self._page: Optional[Page] = None
        # Directorio del perfil persistente (preserva TODO: cookies, localStorage, IndexedDB)
        self._profile_dir = os.path.join(
            os.path.dirname(__file__), ".automeli_browser_profile"
        )
        # Mantener por compatibilidad con versión anterior
        self._session_file = os.path.join(
            os.path.dirname(__file__), ".automeli_session.json"
        )

    # ── Sesión ───────────────────────────────────────────────────────────

    def _sesion_existe(self) -> bool:
        """Verifica si existe un perfil de navegador guardado."""
        return os.path.isdir(self._profile_dir)

    def _es_url_login(self, url: str) -> bool:
        """Determina si la URL corresponde a la pantalla de login."""
        url_limpia = url.rstrip("/")
        automeli_base = AUTOMELI_URL.rstrip("/")
        return (
            url_limpia == automeli_base
            or any(k in url for k in ["login", "sign-in", "signin", "auth"])
        )

    async def _iniciar_sesion(self) -> Page:
        """
        Abre el navegador con perfil persistente y retorna una página autenticada.
        El perfil persistente preserva cookies, localStorage e IndexedDB completos.
        Si no hay perfil, lanza error indicando que hay que ejecutar setup primero.
        """
        if not self._sesion_existe():
            raise RuntimeError(
                "No hay sesión activa de Automeli. "
                "Usa 'automeli_setup_sesion' para iniciar sesión con Google primero."
            )

        playwright = await async_playwright().start()

        # Eliminar SingletonLock si existe — evita error exitCode=21 al reusar el perfil
        lock_file = os.path.join(self._profile_dir, "SingletonLock")
        if os.path.exists(lock_file):
            os.remove(lock_file)
        lock_socket = os.path.join(self._profile_dir, "SingletonSocket")
        if os.path.exists(lock_socket):
            os.remove(lock_socket)

        # Perfil persistente con Chrome real y anti-detección
        self._context = await playwright.chromium.launch_persistent_context(
            user_data_dir=self._profile_dir,
            headless=True,
            channel="chrome",
            viewport={"width": 1280, "height": 800},
            args=["--disable-blink-features=AutomationControlled"],
            ignore_default_args=["--enable-automation"],
        )
        page = await self._context.new_page()

        # Navegar al dashboard
        await page.goto(f"{AUTOMELI_URL}/dashboard", wait_until="networkidle", timeout=30000)

        # Si redirige a login, la sesión expiró — indicar al usuario que haga setup de nuevo
        if self._es_url_login(page.url):
            await self._hacer_login(page)

        return page

    async def _hacer_login(self, page: Page) -> None:
        """
        Sesión expirada. Con Google SSO no es posible hacer login automático en modo headless.
        Se instruye al usuario a ejecutar 'automeli_setup_sesion' de nuevo.
        """
        raise RuntimeError(
            "La sesión de Automeli expiró. "
            "Ejecuta 'automeli_setup_sesion' de nuevo para renovarla. "
            "Se abrirá el navegador para que hagas login con Google."
        )

    async def setup_sesion_google(self) -> dict:
        """
        Abre el navegador en modo VISIBLE con perfil persistente para que el usuario
        inicie sesión en Automeli con Google SSO.

        El perfil se guarda en .automeli_browser_profile/ y preserva cookies,
        localStorage e IndexedDB completos para reutilización futura sin login.

        Solo necesitas hacerlo una vez (o cuando la sesión expire).
        """
        # Limpiar perfil anterior para evitar conflictos con sesión vieja
        if os.path.isdir(self._profile_dir):
            shutil.rmtree(self._profile_dir)
        os.makedirs(self._profile_dir, exist_ok=True)

        playwright = await async_playwright().start()

        # Modo visible + Chrome real + anti-detección = Google no bloquea el login
        context = await playwright.chromium.launch_persistent_context(
            user_data_dir=self._profile_dir,
            headless=False,
            channel="chrome",  # Usa Chrome real instalado, no Chromium
            viewport={"width": 1280, "height": 800},
            args=[
                "--start-maximized",
                "--disable-blink-features=AutomationControlled",
            ],
            ignore_default_args=["--enable-automation"],
        )
        page = await context.new_page()

        try:
            await page.goto(f"{AUTOMELI_URL}/", wait_until="networkidle")

            # Intentar clic automático en 'Continuar con Google'
            try:
                google_btn = page.locator(
                    "text='Continuar con Google', "
                    "text='Continue with Google', "
                    "button:has-text('Google'), "
                    "a:has-text('Google')"
                ).first
                await google_btn.click(timeout=8000)
            except Exception:
                pass  # El usuario puede hacer clic manualmente

            # Esperar hasta que la URL deje de ser la pantalla de login (máx 2 minutos)
            print("[Automeli Setup] Esperando que completes el login con Google...")
            await page.wait_for_function(
                f"""
                () => {{
                    const url = window.location.href.replace(/\/$/, '');
                    const base = '{AUTOMELI_URL.rstrip("/")}';
                    const isLogin = url === base
                        || url.includes('login')
                        || url.includes('sign-in')
                        || url.includes('signin');
                    return !isLogin;
                }}
                """,
                timeout=120000,
            )

            # Esperar 2s adicionales para que Automeli termine de inicializar su sesión
            await page.wait_for_timeout(2000)

            final_url = page.url
            return {
                "ok": True,
                "url_final": final_url,
                "perfil_guardado": self._profile_dir,
                "mensaje": (
                    "Sesión de Automeli guardada exitosamente en perfil persistente. "
                    "Ya puedes usar automeli_publicar_producto y "
                    "automeli_ver_estado_publicaciones sin volver a hacer login."
                ),
            }

        except Exception as e:
            return {
                "ok": False,
                "error": str(e),
                "sugerencia": (
                    "Asegúrate de completar el login con Google "
                    "dentro de los 2 minutos que el navegador está abierto."
                ),
            }
        finally:
            await context.close()
            await playwright.stop()

    # ── Publicar desde Amazon ────────────────────────────────────────────

    async def publicar_desde_amazon(
        self,
        asin: str,
        precio_cop: float,
        cantidad: int = 1,
    ) -> dict:
        """
        Publica un producto de Amazon en Mercado Libre via Automeli.

        Flujo en la UI de Automeli:
        1. Ir a "Nueva publicación" o "Publicar producto"
        2. Ingresar el ASIN en el campo de búsqueda
        3. Configurar precio y cantidad
        4. Confirmar publicación
        """
        page = await self._iniciar_sesion()

        try:
            # Navegar a crear publicación
            await page.goto(f"{AUTOMELI_URL}/publish", wait_until="networkidle")

            # Esperar campo ASIN
            await page.wait_for_selector(
                "input[placeholder*='ASIN'], input[name*='asin']", timeout=10000
            )
            await page.fill("input[placeholder*='ASIN'], input[name*='asin']", asin)

            # Buscar / cargar producto
            await page.keyboard.press("Enter")
            await page.wait_for_selector(".product-preview, .product-info", timeout=20000)

            # Configurar precio
            precio_selector = "input[name*='price'], input[placeholder*='precio'], input[placeholder*='price']"
            await page.wait_for_selector(precio_selector, timeout=5000)
            await page.fill(precio_selector, str(precio_cop))

            # Configurar cantidad
            cantidad_selector = "input[name*='quantity'], input[name*='stock'], input[placeholder*='stock']"
            try:
                await page.fill(cantidad_selector, str(cantidad))
            except Exception:
                pass  # Algunos flujos no piden cantidad

            # Confirmar publicación
            await page.click(
                "button:has-text('Publicar'), button:has-text('Publish'), button[type='submit']"
            )

            # Esperar confirmación
            await page.wait_for_selector(
                ".success, .alert-success, [class*='success']", timeout=30000
            )

            # Intentar capturar el item_id generado
            item_id = None
            try:
                texto = await page.text_content(".success, .alert-success")
                import re
                match = re.search(r"MCO\d+", texto or "")
                if match:
                    item_id = match.group(0)
            except Exception:
                pass

            return {
                "ok": True,
                "asin": asin,
                "precio_cop": precio_cop,
                "cantidad": cantidad,
                "item_id_ml": item_id,
                "mensaje": f"Producto ASIN {asin} publicado exitosamente en Mercado Libre Colombia.",
            }

        except Exception as e:
            screenshot_path = os.path.join(os.path.dirname(__file__), f"automeli_error_{asin}.png")
            try:
                await page.screenshot(path=screenshot_path)
            except Exception:
                pass

            return {
                "ok": False,
                "asin": asin,
                "error": str(e),
                "screenshot": screenshot_path,
                "sugerencia": (
                    "Verifica que las credenciales de Automeli sean correctas, "
                    "o que el ASIN exista en Amazon."
                ),
            }
        finally:
            await page.close()

    # ── Ver estado de publicaciones ──────────────────────────────────────

    async def ver_estado_publicaciones(self, limite: int = 10) -> dict:
        """
        Consulta el estado de las últimas publicaciones en Automeli.
        Devuelve ASIN, título, estado (publicado/pendiente/error) y item_id en ML.
        """
        page = await self._iniciar_sesion()

        try:
            # Ir a Mis Productos (URL correcta según el menú de Automeli)
            await page.goto(f"{AUTOMELI_URL}/dashboard/products", wait_until="networkidle", timeout=30000)

            # Guardar screenshot y HTML para diagnóstico
            debug_dir = os.path.dirname(__file__)
            screenshot_path = os.path.join(debug_dir, "debug_automeli.png")
            html_path = os.path.join(debug_dir, "debug_automeli.html")
            await page.screenshot(path=screenshot_path, full_page=True)
            html_content = await page.content()
            with open(html_path, "w", encoding="utf-8") as f:
                f.write(html_content)

            # Esperar que cargue el contenido dinámico
            await page.wait_for_timeout(3000)

            current_url = page.url
            page_title = await page.title()

            # Extraer filas con múltiples selectores — sin depender de uno específico
            productos = await page.evaluate(f"""
                () => {{
                    const selectors = [
                        'table tbody tr',
                        '[class*="product"] [class*="row"]',
                        '[class*="product"] [class*="item"]',
                        '[class*="list"] [class*="row"]',
                        '[class*="card"]',
                        'tr',
                    ];
                    for (const sel of selectors) {{
                        const rows = document.querySelectorAll(sel);
                        if (rows.length > 0) {{
                            const result = [];
                            let count = 0;
                            for (const row of rows) {{
                                if (count >= {limite}) break;
                                if (!row || !row.innerText) continue;
                                const texto = row.innerText.trim();
                                if (texto) {{
                                    result.push({{ texto, selector_usado: sel }});
                                    count++;
                                }}
                            }}
                            if (result.length > 0) return result;
                        }}
                    }}
                    // Fallback: texto visible completo
                    const bodyText = document.body ? document.body.innerText.slice(0, 3000) : 'sin contenido';
                    return [{{ texto: bodyText, selector_usado: 'body_fallback' }}];
                }}
            """)

            return {
                "ok": True,
                "url_actual": current_url,
                "titulo_pagina": page_title,
                "total_mostrados": len(productos),
                "publicaciones": productos,
                "debug": {
                    "screenshot": screenshot_path,
                    "html": html_path,
                },
            }

        except Exception as e:
            return {
                "ok": False,
                "error": str(e),
                "url_al_fallar": page.url if page else "desconocida",
            }
        finally:
            await page.close()

    # ── Publicación masiva ──────────────────────────────────────────────────

    async def publicar_masivo(
        self,
        productos: list,
        pausa_segundos: float = 3.0,
    ) -> dict:
        """
        Publica una lista de productos de Amazon en Mercado Libre via Automeli.

        Cada elemento de la lista debe tener:
          - asin (str, 10 chars)
          - precio_cop (float)
          - cantidad (int, opcional, default 1)

        Args:
            productos: lista de dicts con asin, precio_cop, cantidad
            pausa_segundos: segundos de espera entre publicaciones (default 3)

        Returns:
            dict con resumen: total, exitosos, fallidos, detalle por producto
        """
        import asyncio

        exitosos = []
        fallidos = []

        for i, p in enumerate(productos):
            asin = p.get("asin", "").strip()
            precio_cop = p.get("precio_cop", 0)
            cantidad = p.get("cantidad", 1)

            if not asin or len(asin) != 10:
                fallidos.append({
                    "asin": asin,
                    "error": "ASIN inválido (debe tener 10 caracteres)",
                    "indice": i,
                })
                continue

            if not precio_cop or precio_cop <= 0:
                fallidos.append({
                    "asin": asin,
                    "error": "precio_cop debe ser mayor a 0",
                    "indice": i,
                })
                continue

            try:
                resultado = await self.publicar_desde_amazon(
                    asin=asin,
                    precio_cop=float(precio_cop),
                    cantidad=int(cantidad),
                )
                if resultado.get("ok"):
                    exitosos.append({
                        "asin": asin,
                        "precio_cop": precio_cop,
                        "cantidad": cantidad,
                        "item_id_ml": resultado.get("item_id_ml"),
                        "indice": i,
                    })
                else:
                    fallidos.append({
                        "asin": asin,
                        "error": resultado.get("error", "Error desconocido"),
                        "indice": i,
                    })
            except Exception as e:
                fallidos.append({
                    "asin": asin,
                    "error": str(e),
                    "indice": i,
                })

            # Pausa entre publicaciones para no sobrecargar Automeli
            if i < len(productos) - 1:
                await asyncio.sleep(pausa_segundos)

        return {
            "ok": True,
            "total": len(productos),
            "exitosos": len(exitosos),
            "fallidos": len(fallidos),
            "tasa_exito": f"{round(len(exitosos)/len(productos)*100, 1)}%" if productos else "0%",
            "detalle_exitosos": exitosos,
            "detalle_fallidos": fallidos,
        }

    # ── Scrape y publicar desde URL de Amazon ───────────────────────────

    async def scrape_amazon_url(
        self,
        url: str,
        precio_min_usd: float = 20,
        precio_max_usd: float = 1000,
        cantidad_default: int = 1,
    ) -> dict:
        """
        Scrapea una página de resultados de Amazon, extrae ASINs y precios USD,
        y filtra por rango de precio. La tasa de cambio y margen los maneja
        Automeli internamente según su configuración.
        """
        import re

        playwright = await async_playwright().start()
        browser = await playwright.chromium.launch(
            headless=True,
            channel="chrome",
            args=["--disable-blink-features=AutomationControlled"],
            ignore_default_args=["--enable-automation"],
        )
        context = await browser.new_context(
            viewport={"width": 1280, "height": 900},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            locale="es-CO",
        )
        page = await context.new_page()

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(3000)

            # Extraer productos de la página de resultados de Amazon
            productos_raw = await page.evaluate("""
                () => {
                    const results = [];
                    // Selector principal de tarjetas de producto
                    const cards = document.querySelectorAll(
                        '[data-component-type="s-search-result"], [data-asin]'
                    );
                    for (const card of cards) {
                        const asin = card.getAttribute('data-asin');
                        if (!asin || asin.length !== 10) continue;

                        // Precio: intentar varios selectores
                        let precio_usd = null;
                        const priceSelectors = [
                            '.a-price .a-offscreen',
                            '.a-price-whole',
                            '[data-a-color="base"] .a-offscreen',
                            '.s-price-instructions-style .a-offscreen',
                        ];
                        for (const sel of priceSelectors) {
                            const el = card.querySelector(sel);
                            if (el) {
                                const txt = el.innerText || el.textContent || '';
                                const match = txt.replace(/,/g, '').match(/[\d]+\.?[\d]*/);
                                if (match) {
                                    precio_usd = parseFloat(match[0]);
                                    break;
                                }
                            }
                        }

                        // Título
                        const titleEl = card.querySelector('h2 a span, h2 span, .s-title-instructions-style span');
                        const titulo = titleEl ? titleEl.innerText.trim() : '';

                        if (asin && precio_usd) {
                            results.push({ asin, precio_usd, titulo });
                        }
                    }
                    return results;
                }
            """)

            # Filtrar por rango de precio — sin calcular COP (lo maneja Automeli)
            productos_filtrados = []
            productos_excluidos = []
            for p in productos_raw:
                precio = p.get("precio_usd") or 0
                if precio_min_usd <= precio <= precio_max_usd:
                    productos_filtrados.append({
                        "asin": p["asin"],
                        "titulo": p.get("titulo", ""),
                        "precio_usd": precio,
                        "cantidad": cantidad_default,
                    })
                else:
                    productos_excluidos.append({
                        "asin": p["asin"],
                        "precio_usd": precio,
                        "razon": f"Precio ${precio} fuera del rango ${precio_min_usd}-${precio_max_usd}",
                    })

            return {
                "ok": True,
                "url": url,
                "total_encontrados": len(productos_raw),
                "total_filtrados": len(productos_filtrados),
                "total_excluidos": len(productos_excluidos),
                "filtros": {
                    "precio_min_usd": precio_min_usd,
                    "precio_max_usd": precio_max_usd,
                    "nota": "Tasa de cambio y margen configurados en Automeli",
                },
                "productos": productos_filtrados,
                "excluidos": productos_excluidos,
            }

        except Exception as e:
            return {
                "ok": False,
                "error": str(e),
                "url": url,
            }
        finally:
            await context.close()
            await browser.close()
            await playwright.stop()

    async def publicar_desde_url_amazon(
        self,
        url: str,
        precio_min_usd: float = 20,
        precio_max_usd: float = 1000,
        cantidad_default: int = 1,
        pausa_segundos: float = 3.0,
        solo_preview: bool = False,
    ) -> dict:
        """
        Pipeline completo: scrapea Amazon → filtra por precio → publica masivamente en Automeli.
        La tasa de cambio y margen los maneja Automeli con su configuración interna.
        Si solo_preview=True, retorna los productos encontrados sin publicar.
        """
        # Paso 1: Scrape Amazon
        scrape = await self.scrape_amazon_url(
            url=url,
            precio_min_usd=precio_min_usd,
            precio_max_usd=precio_max_usd,
            cantidad_default=cantidad_default,
        )

        if not scrape.get("ok"):
            return scrape

        productos = scrape.get("productos", [])

        if not productos:
            return {
                "ok": False,
                "mensaje": "No se encontraron productos dentro del rango de precio especificado.",
                "detalle": scrape,
            }

        # Paso 2: Preview (sin publicar)
        if solo_preview:
            return {
                "ok": True,
                "modo": "preview",
                "mensaje": f"Se encontraron {len(productos)} productos listos para publicar. "
                           f"Llama de nuevo con solo_preview=False para publicarlos.",
                **scrape,
            }

        # Paso 3: Publicar masivamente
        resultado_masivo = await self.publicar_masivo(
            productos=productos,
            pausa_segundos=pausa_segundos,
        )

        return {
            "ok": True,
            "modo": "publicacion",
            "scrape_resumen": {
                "total_encontrados": scrape["total_encontrados"],
                "total_filtrados": scrape["total_filtrados"],
                "total_excluidos": scrape["total_excluidos"],
            },
            **resultado_masivo,
        }