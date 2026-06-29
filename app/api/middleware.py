import http
import logging
import time

from fastapi import Request

logger = logging.getLogger(__name__)

async def log_request_middleware(request: Request, call_next):
    start_time = time.perf_counter()
    response = await call_next(request)
    process_time = (time.perf_counter() - start_time) * 1000

    url = f"{request.url.path}?{request.query_params}" if request.query_params else request.url.path
    
    try:
        status_phrase = http.HTTPStatus(response.status_code).phrase
    except ValueError:
        status_phrase = ""

    logger.info(
        "%s - %s %s %d %s %.2fms",
        request.client.host if request.client else "unknown",
        request.method,
        url,
        response.status_code,
        status_phrase,
        process_time
    )
    return response