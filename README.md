# MCP Dropshipping — Mercado Libre + Automeli

Servidor MCP en Python para gestionar tu negocio de dropshipping directamente desde Claude.

## Herramientas disponibles

### Mercado Libre (API oficial)
| Herramienta | Qué hace |
|---|---|
| `ml_ver_mensajes` | Ver conversaciones con compradores |
| `ml_responder_mensaje` | Responder a un comprador |
| `ml_ver_preguntas` | Ver preguntas pre-venta sin responder |
| `ml_responder_pregunta` | Responder pregunta de un comprador |
| `ml_ver_ordenes` | Ver ventas recientes |
| `ml_ver_orden_detalle` | Detalle completo de una venta |
| `ml_ver_metricas` | Visitas, ventas y conversión de un producto |
| `ml_ver_reclamos` | Ver reclamos post-venta |
| `ml_buscar_publicaciones` | Buscar en tu catálogo de ML |

### Automeli (automatización web)
| Herramienta | Qué hace |
|---|---|
| `automeli_publicar_producto` | Publicar un ASIN de Amazon en ML |
| `automeli_ver_estado_publicaciones` | Ver estado de publicaciones recientes |

---

## Instalación

### 1. Clonar y entrar al directorio
```bash
cd mcp_dropshipping
```

### 2. Crear entorno virtual e instalar dependencias
```bash
python -m venv venv
source venv/bin/activate       # Linux/Mac
# venv\Scripts\activate        # Windows

pip install -r requirements.txt
playwright install chromium
```

### 3. Configurar credenciales

Edita el archivo `.env` con tus datos:

```env
ML_APP_ID=TU_APP_ID          # Portal developers → tu app → Credenciales
ML_SECRET_KEY=TU_SECRET_KEY  # Portal developers → tu app → Credenciales
ML_SELLER_ID=TU_SELLER_ID    # Tu ID de vendedor ML
ML_SITE_ID=MCO
```

### 4. Obtener tokens (una sola vez)

Ejecuta el script de configuración inicial:

```bash
python get_token.py
```

Este script:
1. Te abre el navegador para autorizar tu app en Mercado Libre
2. Captura automáticamente el código OAuth
3. Guarda `ML_ACCESS_TOKEN` y `ML_REFRESH_TOKEN` en el `.env`

> ✅ **A partir de aquí el token se renueva solo.** Cuando el `access_token`
> expira (~6 horas), `ml_client.py` lo renueva automáticamente usando el
> `refresh_token` (válido por 6 meses) sin ninguna intervención manual.

> ⚠️ Antes de ejecutar `get_token.py`, asegúrate de configurar en el portal
> de developers la siguiente URL como **Redirect URI** de tu app:
> `http://localhost:8765/callback`

---

## Conectar a Claude.ai

### Opción A — Claude Desktop (recomendado)
Editar `~/Library/Application Support/Claude/claude_desktop_config.json` (Mac) o
`%APPDATA%\Claude\claude_desktop_config.json` (Windows):

```json
{
  "mcpServers": {
    "dropshipping": {
      "command": "/ruta/absoluta/a/venv/bin/python",
      "args": ["/ruta/absoluta/a/mcp_dropshipping/server.py"],
      "env": {
        "ML_ACCESS_TOKEN": "tu_token",
        "ML_SELLER_ID": "tu_seller_id",
        "ML_SITE_ID": "MCO",
        "AUTOMELI_EMAIL": "tu@email.com",
        "AUTOMELI_PASSWORD": "tu_password"
      }
    }
  }
}
```

### Opción B — Servidor HTTP (para Claude.ai web)
```bash
# Editar server.py: cambiar mcp.run() por:
# mcp.run(transport="streamable_http", port=8000)

python server.py
# Exponer con ngrok: ngrok http 8000
```

---

## Ejemplos de uso en Claude

Una vez conectado, puedes escribirle a Claude:

```
"¿Tengo mensajes sin leer de compradores?"
"Respóndele a Juan que su pedido fue enviado ayer"
"¿Cuántas ventas tuve esta semana?"
"¿Qué producto tiene más visitas en los últimos 30 días?"
"Muéstrame las preguntas sin responder"
"Publica el ASIN B09JQMJHXY a $280.000 COP"
"¿Cómo va la publicación del iPhone 14?"
```

---

## Estructura del proyecto

```
mcp_dropshipping/
├── server.py          ← Servidor MCP principal (herramientas)
├── ml_client.py       ← Cliente API REST Mercado Libre
├── automeli_client.py ← Cliente Automeli (Playwright)
├── requirements.txt
├── .env.example
└── .env               ← ⚠️ NO subir a git
```

---

## Notas importantes

- El Access Token de ML expira cada 6 horas. Para automatizar la renovación usa `refresh_token`.
- Automeli usa sesión de navegador — si Automeli cambia su UI el scraping puede fallar.
- El archivo `.automeli_session.json` guarda las cookies de sesión para no hacer login cada vez.
- Mercado Libre Colombia usa site_id `MCO`.
