"""
Servidor MCP para dropshipping en Mercado Libre + Automeli
Herramientas: mensajes, órdenes, métricas, preguntas, reclamos (ML)
              publicación masiva desde Amazon (Automeli via Playwright)
"""

import json
import os
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict
from mcp.server.fastmcp import FastMCP
from dotenv import load_dotenv

from ml_client import MercadoLibreClient
from automeli_client import AutomeliClient

load_dotenv()

mcp = FastMCP("dropshipping_mcp")

# ── Clientes globales ────────────────────────────────────────────────────────
_ml = MercadoLibreClient(
    access_token=os.getenv("ML_ACCESS_TOKEN", ""),
    seller_id=os.getenv("ML_SELLER_ID", ""),
    site_id=os.getenv("ML_SITE_ID", "MCO"),          # MCO = Colombia
)
_automeli = AutomeliClient(
    email=os.getenv("AUTOMELI_EMAIL", ""),
    password=os.getenv("AUTOMELI_PASSWORD", ""),
)


# ═══════════════════════════════════════════════════════════════════════════
# MODELOS DE ENTRADA
# ═══════════════════════════════════════════════════════════════════════════

class VerMensajesInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    limite: int = Field(default=20, description="Cantidad de mensajes a traer (máx 50)", ge=1, le=50)
    solo_sin_leer: bool = Field(default=False, description="Si True, trae sólo mensajes sin leer")

class ResponderMensajeInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    pack_id: str = Field(..., description="ID del hilo de conversación (pack_id de ML)", min_length=1)
    buyer_id: str = Field(..., description="ID del comprador", min_length=1)
    texto: str = Field(..., description="Texto de la respuesta que quieres enviar", min_length=1, max_length=2000)

class VerOrdenesInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    estado: Optional[str] = Field(
        default=None,
        description="Filtrar por estado: 'paid', 'pending', 'cancelled', 'shipped'. Dejar vacío para todas."
    )
    limite: int = Field(default=20, description="Cantidad de órdenes a traer (máx 50)", ge=1, le=50)

class VerOrdenDetalleInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    orden_id: str = Field(..., description="ID de la orden de Mercado Libre", min_length=1)

class VerMetricasInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    item_id: str = Field(..., description="ID del producto en ML (ej: MCO123456789)", min_length=1)
    dias: int = Field(default=30, description="Período en días para las métricas (7, 30 o 60)", ge=7, le=60)

class VerPreguntasInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    item_id: Optional[str] = Field(
        default=None,
        description="Filtrar preguntas de un ítem específico. Dejar vacío para ver todas las pendientes."
    )
    limite: int = Field(default=20, description="Cantidad de preguntas (máx 50)", ge=1, le=50)

class ResponderPreguntaInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question_id: str = Field(..., description="ID de la pregunta en ML", min_length=1)
    texto: str = Field(..., description="Texto de la respuesta", min_length=1, max_length=2000)

class VerReclamosInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    estado: Optional[str] = Field(
        default=None,
        description="Estado del reclamo: 'opened', 'closed'. Dejar vacío para todos."
    )
    limite: int = Field(default=20, description="Cantidad de reclamos (máx 50)", ge=1, le=50)

class BuscarPublicacionesInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    query: Optional[str] = Field(default=None, description="Texto a buscar en título del producto")
    estado: Optional[str] = Field(
        default="active",
        description="Estado de la publicación: 'active', 'paused', 'closed'. Default: active"
    )
    limite: int = Field(default=20, description="Cantidad de publicaciones (máx 50)", ge=1, le=50)
    offset: int = Field(default=0, description="Desde qué posición traer (para paginación)", ge=0)

class EditarPublicacionInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    item_id: str = Field(..., description="ID del producto en ML (ej: MCO123456789)", min_length=1)
    titulo: Optional[str] = Field(default=None, description="Nuevo título (máx 60 caracteres)", max_length=60)
    precio: Optional[float] = Field(default=None, description="Nuevo precio en pesos colombianos", gt=0)
    stock: Optional[int] = Field(default=None, description="Nueva cantidad de stock disponible", ge=0)
    descripcion: Optional[str] = Field(default=None, description="Nueva descripción del producto (texto plano)", max_length=50000)

class PausarReactivarInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    item_id: str = Field(..., description="ID del producto en ML (ej: MCO123456789)", min_length=1)

# Automeli
class PublicarDesdeAmazonInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    asin: str = Field(..., description="ASIN del producto en Amazon (ej: B09JQMJHXY)", min_length=10, max_length=10)
    precio_cop: float = Field(..., description="Precio de venta en pesos colombianos (COP)", gt=0)
    cantidad: int = Field(default=1, description="Stock disponible para publicar", ge=1, le=9999)

class VerEstadoAutomelInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    limite: int = Field(default=10, description="Últimas N publicaciones a revisar", ge=1, le=50)

class SetupSesionAutomelInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

class ProductoMasivoItem(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    asin: str = Field(..., description="ASIN del producto en Amazon (10 caracteres)", min_length=10, max_length=10)
    precio_cop: float = Field(..., description="Precio de venta en pesos colombianos (COP)", gt=0)
    cantidad: int = Field(default=1, description="Stock disponible", ge=1, le=9999)

class PublicarMasivoInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    productos: list[ProductoMasivoItem] = Field(..., description="Lista de productos a publicar", min_length=1, max_length=500)
    pausa_segundos: float = Field(default=3.0, description="Segundos de pausa entre publicaciones (default 3)", ge=1.0, le=30.0)

class PublicarDesdeUrlAmazonInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    url: str = Field(..., description="URL de resultados de Amazon (ej: amazon.com/s?k=sillas)", min_length=10)
    precio_min_usd: float = Field(default=20, description="Precio mínimo en USD para filtrar productos (default 20)", ge=0)
    precio_max_usd: float = Field(default=1000, description="Precio máximo en USD para filtrar productos (default 1000)", ge=0)
    cantidad_default: int = Field(default=1, description="Stock por defecto para cada producto", ge=1, le=9999)
    pausa_segundos: float = Field(default=3.0, description="Segundos entre publicaciones en Automeli", ge=1.0, le=30.0)
    solo_preview: bool = Field(default=True, description="Si True, solo muestra los productos sin publicar. Pasar False para publicar.")


# ═══════════════════════════════════════════════════════════════════════════
# HERRAMIENTAS — MERCADO LIBRE
# ═══════════════════════════════════════════════════════════════════════════

@mcp.tool(
    name="ml_ver_mensajes",
    annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}
)
async def ml_ver_mensajes(params: VerMensajesInput) -> str:
    """
    Muestra los mensajes recibidos de compradores en Mercado Libre.
    Retorna el hilo de conversación con pack_id, nombre del comprador,
    ítem comprado y el último mensaje. Útil para ver qué clientes
    necesitan respuesta.

    Args:
        params: limite (int), solo_sin_leer (bool)

    Returns:
        str: JSON con lista de conversaciones y sus mensajes.
    """
    try:
        resultado = await _ml.obtener_mensajes(
            limite=params.limite,
            solo_sin_leer=params.solo_sin_leer
        )
        return json.dumps(resultado, ensure_ascii=False, indent=2)
    except Exception as e:
        return _error(e)


@mcp.tool(
    name="ml_responder_mensaje",
    annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True}
)
async def ml_responder_mensaje(params: ResponderMensajeInput) -> str:
    """
    Envía una respuesta a un comprador dentro de un hilo de conversación
    en Mercado Libre. Usar pack_id y buyer_id obtenidos de ml_ver_mensajes.

    Args:
        params: pack_id (str), buyer_id (str), texto (str)

    Returns:
        str: Confirmación del envío o error detallado.
    """
    try:
        resultado = await _ml.responder_mensaje(
            pack_id=params.pack_id,
            buyer_id=params.buyer_id,
            texto=params.texto
        )
        return json.dumps(resultado, ensure_ascii=False, indent=2)
    except Exception as e:
        return _error(e)


@mcp.tool(
    name="ml_ver_ordenes",
    annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}
)
async def ml_ver_ordenes(params: VerOrdenesInput) -> str:
    """
    Lista las órdenes de venta del vendedor en Mercado Libre.
    Muestra comprador, producto, precio, estado de pago y envío.

    Args:
        params: estado (str opcional), limite (int)

    Returns:
        str: JSON con lista de órdenes ordenadas de más reciente a más antigua.
    """
    try:
        resultado = await _ml.obtener_ordenes(
            estado=params.estado,
            limite=params.limite
        )
        return json.dumps(resultado, ensure_ascii=False, indent=2)
    except Exception as e:
        return _error(e)


@mcp.tool(
    name="ml_ver_orden_detalle",
    annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}
)
async def ml_ver_orden_detalle(params: VerOrdenDetalleInput) -> str:
    """
    Obtiene el detalle completo de una orden específica: datos del comprador,
    dirección de envío, productos comprados, pagos y estado del envío.

    Args:
        params: orden_id (str)

    Returns:
        str: JSON con todos los detalles de la orden.
    """
    try:
        resultado = await _ml.obtener_orden_detalle(orden_id=params.orden_id)
        return json.dumps(resultado, ensure_ascii=False, indent=2)
    except Exception as e:
        return _error(e)


@mcp.tool(
    name="ml_ver_metricas",
    annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}
)
async def ml_ver_metricas(params: VerMetricasInput) -> str:
    """
    Retorna métricas clave de una publicación: visitas totales, unidades vendidas,
    tasa de conversión y comparación con período anterior. Útil para evaluar
    el rendimiento de un producto específico.

    Args:
        params: item_id (str), dias (int: 7, 30 o 60)

    Returns:
        str: JSON con visitas, ventas, CVR y tendencia.
    """
    try:
        resultado = await _ml.obtener_metricas(
            item_id=params.item_id,
            dias=params.dias
        )
        return json.dumps(resultado, ensure_ascii=False, indent=2)
    except Exception as e:
        return _error(e)


@mcp.tool(
    name="ml_ver_preguntas",
    annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}
)
async def ml_ver_preguntas(params: VerPreguntasInput) -> str:
    """
    Lista las preguntas sin responder de los compradores sobre tus publicaciones.
    Muestra question_id, ítem al que pertenece, texto de la pregunta y fecha.

    Args:
        params: item_id (str opcional), limite (int)

    Returns:
        str: JSON con lista de preguntas pendientes.
    """
    try:
        resultado = await _ml.obtener_preguntas(
            item_id=params.item_id,
            limite=params.limite
        )
        return json.dumps(resultado, ensure_ascii=False, indent=2)
    except Exception as e:
        return _error(e)


@mcp.tool(
    name="ml_responder_pregunta",
    annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True}
)
async def ml_responder_pregunta(params: ResponderPreguntaInput) -> str:
    """
    Responde una pregunta pre-venta de un comprador en una publicación
    de Mercado Libre. Usar question_id de ml_ver_preguntas.

    Args:
        params: question_id (str), texto (str)

    Returns:
        str: Confirmación o error.
    """
    try:
        resultado = await _ml.responder_pregunta(
            question_id=params.question_id,
            texto=params.texto
        )
        return json.dumps(resultado, ensure_ascii=False, indent=2)
    except Exception as e:
        return _error(e)


@mcp.tool(
    name="ml_ver_reclamos",
    annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}
)
async def ml_ver_reclamos(params: VerReclamosInput) -> str:
    """
    Lista los reclamos post-venta abiertos o cerrados. Muestra claim_id,
    razón del reclamo, orden asociada, comprador y estado actual.

    Args:
        params: estado (str opcional: 'opened'/'closed'), limite (int)

    Returns:
        str: JSON con lista de reclamos.
    """
    try:
        resultado = await _ml.obtener_reclamos(
            estado=params.estado,
            limite=params.limite
        )
        return json.dumps(resultado, ensure_ascii=False, indent=2)
    except Exception as e:
        return _error(e)


@mcp.tool(
    name="ml_buscar_publicaciones",
    annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}
)
async def ml_buscar_publicaciones(params: BuscarPublicacionesInput) -> str:
    """
    Busca y lista las publicaciones propias del vendedor en Mercado Libre.
    Retorna item_id, título, precio, stock disponible y estado.

    Args:
        params: query (str opcional), estado (str), limite (int)

    Returns:
        str: JSON con lista de publicaciones que coinciden con el filtro.
    """
    try:
        resultado = await _ml.buscar_publicaciones(
            query=params.query,
            estado=params.estado,
            limite=params.limite,
            offset=params.offset
        )
        return json.dumps(resultado, ensure_ascii=False, indent=2)
    except Exception as e:
        return _error(e)


@mcp.tool(
    name="ml_editar_publicacion",
    annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}
)
async def ml_editar_publicacion(params: EditarPublicacionInput) -> str:
    """
    Edita una publicación existente en Mercado Libre.
    Puedes cambiar el título, precio, stock y/o descripción.
    Solo se actualizan los campos que envíes — los demás quedan igual.

    Args:
        params: item_id (str), titulo (str opcional), precio (float opcional),
                stock (int opcional), descripcion (str opcional)

    Returns:
        str: JSON con los campos actualizados o error.
    """
    try:
        resultado = await _ml.editar_publicacion(
            item_id=params.item_id,
            titulo=params.titulo,
            precio=params.precio,
            stock=params.stock,
            descripcion=params.descripcion,
        )
        return json.dumps(resultado, ensure_ascii=False, indent=2)
    except Exception as e:
        return _error(e)


@mcp.tool(
    name="ml_pausar_publicacion",
    annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}
)
async def ml_pausar_publicacion(params: PausarReactivarInput) -> str:
    """
    Pausa una publicación activa en Mercado Libre.
    La publicación deja de mostrarse a compradores pero no se elimina.

    Args:
        params: item_id (str)

    Returns:
        str: Confirmación o error.
    """
    try:
        resultado = await _ml.pausar_publicacion(item_id=params.item_id)
        return json.dumps(resultado, ensure_ascii=False, indent=2)
    except Exception as e:
        return _error(e)


@mcp.tool(
    name="ml_reactivar_publicacion",
    annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}
)
async def ml_reactivar_publicacion(params: PausarReactivarInput) -> str:
    """
    Reactiva una publicación que estaba pausada en Mercado Libre.

    Args:
        params: item_id (str)

    Returns:
        str: Confirmación o error.
    """
    try:
        resultado = await _ml.reactivar_publicacion(item_id=params.item_id)
        return json.dumps(resultado, ensure_ascii=False, indent=2)
    except Exception as e:
        return _error(e)


# ═══════════════════════════════════════════════════════════════════════════
# HERRAMIENTAS — AUTOMELI
# ═══════════════════════════════════════════════════════════════════════════

@mcp.tool(
    name="automeli_setup_sesion",
    annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True}
)
async def automeli_setup_sesion(params: SetupSesionAutomelInput) -> str:
    """
    Abre el navegador de forma visible para que el usuario inicie sesión
    en Automeli con Google SSO. Solo necesitas hacerlo una vez — la sesión
    queda guardada y se reutiliza automáticamente en todas las llamadas futuras.

    Pasos:
    1. Se abrirá una ventana de Chromium
    2. Haz clic en 'Continuar con Google'
    3. Completa el login con tu cuenta de Google
    4. El navegador se cerrará solo al detectar que entraste al dashboard

    Returns:
        str: Confirmación de sesión guardada o error.
    """
    try:
        resultado = await _automeli.setup_sesion_google()
        return json.dumps(resultado, ensure_ascii=False, indent=2)
    except Exception as e:
        return _error(e)


@mcp.tool(
    name="automeli_publicar_producto",
    annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True}
)
async def automeli_publicar_producto(params: PublicarDesdeAmazonInput) -> str:
    """
    Publica un producto de Amazon en Mercado Libre usando Automeli.
    Requiere el ASIN de Amazon, el precio en COP y la cantidad de stock.
    Automeli genera automáticamente el título, descripción e imágenes.

    NOTA: Necesita sesión activa de Automeli (credenciales en .env).

    Args:
        params: asin (str, 10 chars), precio_cop (float), cantidad (int)

    Returns:
        str: Resultado de la publicación con item_id en ML o mensaje de error.
    """
    try:
        resultado = await _automeli.publicar_desde_amazon(
            asin=params.asin,
            precio_cop=params.precio_cop,
            cantidad=params.cantidad
        )
        return json.dumps(resultado, ensure_ascii=False, indent=2)
    except Exception as e:
        return _error(e)


@mcp.tool(
    name="automeli_publicar_masivo",
    annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True}
)
async def automeli_publicar_masivo(params: PublicarMasivoInput) -> str:
    """
    Publica múltiples productos de Amazon en Mercado Libre de forma masiva usando Automeli.
    Acepta una lista de hasta 500 productos con ASIN, precio en COP y cantidad.
    Automeli genera título, descripción e imágenes automáticamente para cada uno.
    Incluye pausa configurable entre publicaciones y reporte detallado de éxitos/errores.

    Formatos de la lista:
    - Con cantidad: [{"asin": "B09JQMJHXY", "precio_cop": 150000, "cantidad": 5}, ...]
    - Sin cantidad: [{"asin": "B09JQMJHXY", "precio_cop": 150000}, ...] (default: 1)

    Args:
        params: productos (lista de hasta 500), pausa_segundos (default 3.0)

    Returns:
        str: Resumen con total, exitosos, fallidos y detalle por producto.
    """
    try:
        resultado = await _automeli.publicar_masivo(
            productos=[p.model_dump() for p in params.productos],
            pausa_segundos=params.pausa_segundos,
        )
        return json.dumps(resultado, ensure_ascii=False, indent=2)
    except Exception as e:
        return _error(e)


@mcp.tool(
    name="automeli_publicar_desde_url_amazon",
    annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True}
)
async def automeli_publicar_desde_url_amazon(params: PublicarDesdeUrlAmazonInput) -> str:
    """
    Pipeline completo de publicación masiva desde Amazon a Mercado Libre:

    1. Recibe una URL de resultados de Amazon (ej: búsqueda por categoría)
    2. Scrapea automáticamente todos los ASINs y precios de esa página
    3. Filtra productos por rango de precio en USD
    4. Calcula el precio en COP: precio_usd × tasa_cambio × margen
    5. Publica todos los productos en Mercado Libre via Automeli

    Por defecto solo_preview=True: muestra los productos sin publicar para revisar.
    Cuando estés listo, pasa solo_preview=False para publicar.

    Args:
        params: url, precio_min_usd, precio_max_usd, tasa_cambio, margen,
                cantidad_default, pausa_segundos, solo_preview

    Returns:
        str: Preview con productos encontrados, o reporte de publicación masiva.
    """
    try:
        resultado = await _automeli.publicar_desde_url_amazon(
            url=params.url,
            precio_min_usd=params.precio_min_usd,
            precio_max_usd=params.precio_max_usd,
            cantidad_default=params.cantidad_default,
            pausa_segundos=params.pausa_segundos,
            solo_preview=params.solo_preview,
        )
        return json.dumps(resultado, ensure_ascii=False, indent=2)
    except Exception as e:
        return _error(e)


@mcp.tool(
    name="automeli_ver_estado_publicaciones",
    annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}
)
async def automeli_ver_estado_publicaciones(params: VerEstadoAutomelInput) -> str:
    """
    Revisa el estado de las últimas publicaciones realizadas desde Automeli.
    Muestra si están publicadas, en proceso, con error o pendientes en ML.

    Args:
        params: limite (int)

    Returns:
        str: JSON con lista de publicaciones recientes y su estado.
    """
    try:
        resultado = await _automeli.ver_estado_publicaciones(limite=params.limite)
        return json.dumps(resultado, ensure_ascii=False, indent=2)
    except Exception as e:
        return _error(e)


# ═══════════════════════════════════════════════════════════════════════════
# UTILIDADES
# ═══════════════════════════════════════════════════════════════════════════

def _error(e: Exception) -> str:
    """Formatea errores de manera consistente y accionable."""
    import httpx
    if isinstance(e, httpx.HTTPStatusError):
        codigo = e.response.status_code
        mensajes = {
            400: "Error 400: Parámetros incorrectos. Verifica los datos enviados.",
            401: "Error 401: Token de acceso inválido o expirado. Renueva ML_ACCESS_TOKEN en .env",
            403: "Error 403: Sin permiso para esta operación.",
            404: "Error 404: Recurso no encontrado. Verifica el ID.",
            429: "Error 429: Límite de peticiones alcanzado. Espera un momento.",
        }
        return json.dumps({"error": mensajes.get(codigo, f"Error HTTP {codigo}: {str(e)}")})
    return json.dumps({"error": f"{type(e).__name__}: {str(e)}"})


if __name__ == "__main__":
    mcp.run()
