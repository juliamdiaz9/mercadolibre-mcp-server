"""
Cliente para la API REST de Mercado Libre.
Documentación oficial: https://developers.mercadolibre.com.co
"""

import os
from pathlib import Path
from typing import Optional, Any
import httpx
from dotenv import set_key, load_dotenv

ML_API = "https://api.mercadolibre.com"
ENV_PATH = Path(__file__).parent / ".env"


class MercadoLibreClient:
    def __init__(self, access_token: str, seller_id: str, site_id: str = "MCO"):
        self.access_token = access_token
        self.seller_id = seller_id
        self.site_id = site_id

    @property
    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }

    # ── Renovación de token ──────────────────────────────────────────────

    async def _refresh_access_token(self) -> None:
        """
        Renueva el access_token usando el refresh_token y actualiza el .env.
        """
        app_id = os.getenv("ML_APP_ID")
        secret_key = os.getenv("ML_SECRET_KEY")
        refresh_token = os.getenv("ML_REFRESH_TOKEN")

        if not all([app_id, secret_key, refresh_token]):
            raise RuntimeError(
                "Faltan ML_APP_ID, ML_SECRET_KEY o ML_REFRESH_TOKEN en el .env. "
                "No es posible renovar el token automáticamente."
            )

        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(
                "https://api.mercadolibre.com/oauth/token",
                data={
                    "grant_type": "refresh_token",
                    "client_id": app_id,
                    "client_secret": secret_key,
                    "refresh_token": refresh_token,
                },
            )
            r.raise_for_status()
            tokens = r.json()

        # Actualizar tokens en memoria y en el .env
        self.access_token = tokens["access_token"]
        set_key(str(ENV_PATH), "ML_ACCESS_TOKEN", tokens["access_token"])
        set_key(str(ENV_PATH), "ML_REFRESH_TOKEN", tokens["refresh_token"])
        load_dotenv(ENV_PATH, override=True)

    # ── Peticiones base ──────────────────────────────────────────────────

    async def _request(self, method: str, path: str, **kwargs) -> Any:
        """
        Ejecuta una petición HTTP. Si recibe 401, renueva el token y reintenta.
        """
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.request(
                method, f"{ML_API}{path}", headers=self._headers, **kwargs
            )
            if r.status_code == 401:
                await self._refresh_access_token()
                r = await client.request(
                    method, f"{ML_API}{path}", headers=self._headers, **kwargs
                )
            r.raise_for_status()
            return r.json()

    async def _get(self, path: str, params: dict = None) -> Any:
        return await self._request("GET", path, params=params)

    async def _post(self, path: str, body: dict) -> Any:
        return await self._request("POST", path, json=body)

    async def _put(self, path: str, body: dict) -> Any:
        return await self._request("PUT", path, json=body)

    # ── Edición de publicaciones ──────────────────────────────────────────

    async def editar_publicacion(
        self,
        item_id: str,
        titulo: Optional[str] = None,
        precio: Optional[float] = None,
        stock: Optional[int] = None,
        descripcion: Optional[str] = None,
    ) -> dict:
        """
        Edita campos de una publicación existente.
        Endpoint: PUT /items/{item_id}
        Solo envía los campos que se quieran cambiar.
        """
        body = {}
        if titulo is not None:
            body["title"] = titulo
        if precio is not None:
            body["price"] = precio
        if stock is not None:
            body["available_quantity"] = stock

        if not body and descripcion is None:
            raise ValueError("Debes indicar al menos un campo a editar.")

        result = {}
        if body:
            data = await self._put(f"/items/{item_id}", body)
            result["item"] = {
                "item_id": data.get("id"),
                "titulo": data.get("title"),
                "precio": data.get("price"),
                "stock": data.get("available_quantity"),
                "estado": data.get("status"),
            }

        if descripcion is not None:
            await self._put(
                f"/items/{item_id}/description",
                {"plain_text": descripcion}
            )
            result["descripcion"] = {"actualizada": True}

        result["ok"] = True
        return result

    async def pausar_publicacion(self, item_id: str) -> dict:
        """
        Pausa una publicación activa.
        Endpoint: PUT /items/{item_id} → status: paused
        """
        data = await self._put(f"/items/{item_id}", {"status": "paused"})
        return {
            "ok": True,
            "item_id": data.get("id"),
            "estado": data.get("status"),
            "mensaje": "Publicación pausada exitosamente.",
        }

    async def reactivar_publicacion(self, item_id: str) -> dict:
        """
        Reactiva una publicación pausada.
        Endpoint: PUT /items/{item_id} → status: active
        """
        data = await self._put(f"/items/{item_id}", {"status": "active"})
        return {
            "ok": True,
            "item_id": data.get("id"),
            "estado": data.get("status"),
            "mensaje": "Publicación reactivada exitosamente.",
        }

    # ── Mensajes ─────────────────────────────────────────────────────────

    async def obtener_mensajes(self, limite: int = 20, solo_sin_leer: bool = False) -> dict:
        """
        Trae los hilos de mensajes del vendedor.
        Endpoint: GET /messages/packs  (usa el recurso de mensajería post-venta)
        """
        params = {
            "limit": limite,
            "offset": 0,
            "role": "seller",
        }
        if solo_sin_leer:
            params["status"] = "unread"

        data = await self._get(f"/messages/packs/{self.seller_id}", params=params)

        conversaciones = []
        for conv in data.get("conversations", []):
            ultimo = conv.get("last_message", {})
            conversaciones.append({
                "pack_id": conv.get("pack_id"),
                "orden_id": conv.get("order_id"),
                "buyer_id": conv.get("from", {}).get("user_id"),
                "buyer_nombre": conv.get("from", {}).get("name"),
                "item_id": conv.get("context", {}).get("id"),
                "item_titulo": conv.get("context", {}).get("title"),
                "ultimo_mensaje": ultimo.get("text"),
                "fecha": ultimo.get("received_date"),
                "leido": ultimo.get("status") != "unread",
            })

        return {
            "total": data.get("paging", {}).get("total", 0),
            "conversaciones": conversaciones,
        }

    async def responder_mensaje(self, pack_id: str, buyer_id: str, texto: str) -> dict:
        """
        Envía respuesta a un hilo de mensajes.
        Endpoint: POST /messages/packs/{pack_id}/sellers/{seller_id}
        """
        body = {
            "from": {"user_id": self.seller_id, "email": ""},
            "to": [{"user_id": buyer_id, "email": ""}],
            "text": texto,
        }
        data = await self._post(
            f"/messages/packs/{pack_id}/sellers/{self.seller_id}",
            body=body
        )
        return {"ok": True, "message_id": data.get("id"), "estado": "enviado"}

    # ── Órdenes ──────────────────────────────────────────────────────────

    async def obtener_ordenes(self, estado: Optional[str] = None, limite: int = 20) -> dict:
        """
        Lista órdenes del vendedor.
        Endpoint: GET /orders/search?seller={seller_id}
        """
        params = {
            "seller": self.seller_id,
            "limit": limite,
            "offset": 0,
            "sort": "date_desc",
        }
        if estado:
            params["order.status"] = estado

        data = await self._get("/orders/search", params=params)

        ordenes = []
        for o in data.get("results", []):
            items = [
                {
                    "item_id": it["item"]["id"],
                    "titulo": it["item"]["title"],
                    "cantidad": it["quantity"],
                    "precio_unitario": it["unit_price"],
                }
                for it in o.get("order_items", [])
            ]
            ordenes.append({
                "orden_id": o["id"],
                "fecha": o.get("date_created"),
                "estado": o.get("status"),
                "total": o.get("total_amount"),
                "moneda": o.get("currency_id"),
                "buyer_id": o.get("buyer", {}).get("id"),
                "buyer_nombre": o.get("buyer", {}).get("nickname"),
                "items": items,
                "pago_estado": o.get("payments", [{}])[0].get("status") if o.get("payments") else None,
            })

        return {
            "total": data.get("paging", {}).get("total", 0),
            "ordenes": ordenes,
        }

    async def obtener_orden_detalle(self, orden_id: str) -> dict:
        """
        Detalle completo de una orden.
        Endpoint: GET /orders/{orden_id}
        """
        data = await self._get(f"/orders/{orden_id}")

        # Envío
        envio = {}
        if data.get("shipping"):
            try:
                envio_data = await self._get(f"/shipments/{data['shipping']['id']}")
                envio = {
                    "envio_id": envio_data.get("id"),
                    "estado": envio_data.get("status"),
                    "tracking": envio_data.get("tracking_number"),
                    "transportista": envio_data.get("logistic_type"),
                    "direccion": envio_data.get("receiver_address", {}).get("street_name"),
                    "ciudad": envio_data.get("receiver_address", {}).get("city", {}).get("name"),
                }
            except Exception:
                envio = {"envio_id": data["shipping"]["id"]}

        return {
            "orden_id": data["id"],
            "fecha": data.get("date_created"),
            "estado": data.get("status"),
            "total": data.get("total_amount"),
            "moneda": data.get("currency_id"),
            "buyer": {
                "id": data.get("buyer", {}).get("id"),
                "nombre": data.get("buyer", {}).get("nickname"),
                "email": data.get("buyer", {}).get("email"),
                "telefono": data.get("buyer", {}).get("phone", {}).get("number"),
            },
            "productos": [
                {
                    "item_id": it["item"]["id"],
                    "titulo": it["item"]["title"],
                    "cantidad": it["quantity"],
                    "precio_unitario": it["unit_price"],
                }
                for it in data.get("order_items", [])
            ],
            "pagos": [
                {
                    "pago_id": p.get("id"),
                    "estado": p.get("status"),
                    "monto": p.get("total_paid_amount"),
                    "metodo": p.get("payment_type"),
                }
                for p in data.get("payments", [])
            ],
            "envio": envio,
        }

    # ── Métricas ─────────────────────────────────────────────────────────

    async def obtener_metricas(self, item_id: str, dias: int = 30) -> dict:
        """
        Métricas de un ítem: visitas y ventas.
        Endpoint: GET /items/{item_id}/visits/time_window
        """
        # Visitas
        visitas_data = await self._get(
            f"/items/{item_id}/visits/time_window",
            params={"last": dias, "unit": "day"}
        )

        # Info básica del ítem
        item_data = await self._get(f"/items/{item_id}")

        total_visitas = sum(
            v.get("total", 0) for v in visitas_data.get("results", [])
        )

        # Ventas: buscar en órdenes por item_id
        ordenes_data = await self._get(
            "/orders/search",
            params={
                "seller": self.seller_id,
                "q": item_id,
                "limit": 50,
            }
        )
        total_ventas = sum(
            it["quantity"]
            for o in ordenes_data.get("results", [])
            for it in o.get("order_items", [])
            if it["item"]["id"] == item_id
        )

        cvr = round((total_ventas / total_visitas * 100), 2) if total_visitas > 0 else 0

        return {
            "item_id": item_id,
            "titulo": item_data.get("title"),
            "precio": item_data.get("price"),
            "stock": item_data.get("available_quantity"),
            "estado": item_data.get("status"),
            "periodo_dias": dias,
            "visitas_totales": total_visitas,
            "ventas_totales": total_ventas,
            "tasa_conversion_pct": cvr,
        }

    # ── Preguntas ────────────────────────────────────────────────────────

    async def obtener_preguntas(self, item_id: Optional[str] = None, limite: int = 20) -> dict:
        """
        Preguntas pendientes de respuesta.
        Endpoint: GET /questions/search?seller_id=...&status=UNANSWERED
        """
        params = {
            "seller_id": self.seller_id,
            "status": "UNANSWERED",
            "limit": limite,
        }
        if item_id:
            params["item"] = item_id

        data = await self._get("/questions/search", params=params)

        preguntas = [
            {
                "question_id": str(q["id"]),
                "item_id": q.get("item_id"),
                "texto": q.get("text"),
                "buyer_id": q.get("from", {}).get("id"),
                "fecha": q.get("date_created"),
            }
            for q in data.get("questions", [])
        ]

        return {
            "total": data.get("total", 0),
            "preguntas_pendientes": preguntas,
        }

    async def responder_pregunta(self, question_id: str, texto: str) -> dict:
        """
        Responde una pregunta.
        Endpoint: POST /answers
        """
        body = {
            "question_id": int(question_id),
            "text": texto,
        }
        data = await self._post("/answers", body=body)
        return {"ok": True, "answer_id": data.get("id"), "estado": "respondida"}

    # ── Reclamos ─────────────────────────────────────────────────────────

    async def obtener_reclamos(self, estado: Optional[str] = None, limite: int = 20) -> dict:
        """
        Lista reclamos post-venta.
        Endpoint: GET /post-purchase/v1/claims/search
        """
        params = {
            "seller_id": self.seller_id,
            "limit": limite,
            "offset": 0,
        }
        if estado:
            params["status"] = estado

        data = await self._get("/post-purchase/v1/claims/search", params=params)

        reclamos = [
            {
                "claim_id": c.get("id"),
                "orden_id": c.get("resource_id"),
                "razon": c.get("reason_id"),
                "estado": c.get("status"),
                "fecha": c.get("date_created"),
                "resolucion": c.get("resolution", {}).get("type") if c.get("resolution") else None,
            }
            for c in data.get("data", [])
        ]

        return {
            "total": data.get("paging", {}).get("total", 0),
            "reclamos": reclamos,
        }

    # ── Publicaciones ────────────────────────────────────────────────────

    async def buscar_publicaciones(
        self,
        query: Optional[str] = None,
        estado: Optional[str] = "active",
        limite: int = 20,
        offset: int = 0
    ) -> dict:
        """
        Lista publicaciones del vendedor.
        Endpoint: GET /users/{seller_id}/items/search
        """
        params = {
            "limit": limite,
            "offset": offset,
        }
        if estado:
            params["status"] = estado

        data = await self._get(f"/users/{self.seller_id}/items/search", params=params)
        ids = data.get("results", [])

        if not ids:
            return {"total": 0, "publicaciones": []}

        # Traer detalles en batch (máx 20 por llamada)
        ids_str = ",".join(ids[:20])
        items_data = await self._get("/items", params={"ids": ids_str})

        publicaciones = []
        for item in items_data:
            body = item.get("body", {})
            if query and query.lower() not in body.get("title", "").lower():
                continue
            publicaciones.append({
                "item_id": body.get("id"),
                "titulo": body.get("title"),
                "precio": body.get("price"),
                "stock": body.get("available_quantity"),
                "estado": body.get("status"),
                "condicion": body.get("condition"),
                "permalink": body.get("permalink"),
            })

        return {
            "total": data.get("paging", {}).get("total", 0),
            "publicaciones": publicaciones,
        }
