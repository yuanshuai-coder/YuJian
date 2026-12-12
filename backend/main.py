from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from minio.error import MinioException
from redis.exceptions import RedisError
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException

from .api.router import router
from .services.host_metrics import lifespan

app = FastAPI(title="寓见房屋租赁 API", version="0.1.0", lifespan=lifespan)
app.include_router(router)


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    return JSONResponse({"code": exc.status_code, "message": exc.detail, "data": None},
                        status_code=exc.status_code, headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    details = [{"field": ".".join(str(part) for part in issue["loc"]), "type": issue["type"]}
               for issue in exc.errors()]
    return JSONResponse({"code": 422, "message": "请求参数不合法", "data": details}, status_code=422)


@app.exception_handler(OperationalError)
@app.exception_handler(RedisError)
@app.exception_handler(MinioException)
async def storage_error(request, exc):
    return JSONResponse({"code": 503, "message": "服务暂不可用", "data": None}, status_code=503)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    return response


