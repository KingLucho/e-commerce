import json
import logging
import time
from datetime import datetime, timezone

from fastapi import Request
from starlette.responses import Response

logger = logging.getLogger("ecommerce.request")


async def log_request(request: Request, call_next, service: str) -> Response:
    started = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        return response
    finally:
        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "servicio": service,
            "endpoint": request.url.path,
            "metodo": request.method,
            "status_code": status_code,
            "duracion_ms": round((time.perf_counter() - started) * 1000, 3),
        }
        logger.info(json.dumps(event, ensure_ascii=False, separators=(",", ":")))
