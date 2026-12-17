import os
from contextlib import asynccontextmanager
from html import escape
from string import Template
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from . import admin, auth, billing, config as settings, storage, vouchers, writer


@asynccontextmanager
async def lifespan(_):
    settings.validate()
    writer.validate_config()
    storage.init()
    with storage.db(write=True) as conn:
        writer.recover(conn)
    yield


app = FastAPI(title="Foldnote · 叠笺", version="1.1.0", lifespan=lifespan,
              docs_url=None, redoc_url=None, openapi_url=None)
for route in (auth.router, writer.router, billing.router, admin.router, vouchers.router):
    app.include_router(route)


@app.exception_handler(RequestValidationError)
async def invalid_input(_, exc):
    # Never reflect submitted passwords or raw notes in errors.
    return JSONResponse({"detail": "输入格式有误，请检查内容和长度"}, 422)


@app.middleware("http")
async def security(request: Request, call_next):
    if settings.public() and request.url.path != "/health":
        expected_host = urlsplit(os.environ["APP_ORIGIN"]).netloc.lower()
        if request.headers.get("host", "").lower() != expected_host:
            return JSONResponse({"detail": "请求主机不匹配"}, 400)
    if request.method not in ("GET", "HEAD"):
        length = request.headers.get("content-length", "")
        if not length.isdigit() or len(length)>6 or int(length)>64000 or "transfer-encoding" in request.headers:
            return JSONResponse({"detail": "请提交不超过 64 KB 的 JSON"}, 413)
        if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            return JSONResponse({"detail": "仅支持 JSON 请求"}, 415)
        if request.url.path != "/api/billing/sandbox-hook":
            expected = os.getenv("APP_ORIGIN") or str(request.base_url).rstrip("/")
            if (request.headers.get("origin", expected) != expected or
                    request.headers.get("x-app-request") != "foldnote" or
                    request.headers.get("sec-fetch-site") == "cross-site"):
                return JSONResponse({"detail": "请求来源校验失败"}, 403)
    response = await call_next(request)
    response.headers.update({
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Cache-Control": "no-store" if request.url.path.startswith("/api/") else "no-cache",
        "Content-Security-Policy": "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    })
    if settings.public() and request.url.path != "/health":
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


@app.get("/health")
def health():
    with storage.db() as conn:
        conn.execute("SELECT 1 FROM users LIMIT 1")
    return {"ok": True}


@app.get("/api/config")
def config():
    return {"engine": writer.engine(), "sandbox": billing.sandbox(), "plans": storage.PLANS,
            "registration": settings.registration_open(), "public": settings.public()}


INDEX = Template((storage.ROOT / "kit" / "index.html").read_text(encoding="utf-8"))


def public_origin():
    return os.getenv("APP_ORIGIN") or "http://127.0.0.1:" + os.getenv("PORT", "3002")


@app.get("/", response_class=HTMLResponse)
def index(lang: str = "zh", theme: str = ""):
    english = lang == "en"
    night = (theme or os.getenv("LANDING_THEME", "paper")) == "night"
    origin = escape(public_origin())
    return INDEX.substitute(
        language="en" if english else "zh-CN",
        locale="en_US" if english else "zh_CN",
        theme="night" if night else "paper",
        color="#101d35" if night else "#fafaf5",
        origin=origin,
        canonical=origin + ("/?lang=en" if english else "/"),
        title="Foldnote · Meeting notes made useful" if english else "叠笺 Foldnote · 会议整理助手",
        heading="From notes to next steps" if english else "从会议碎片，到行动清单。",
        description=("Turn rough notes into meeting minutes, an action list or a follow-up email with Foldnote."
                     if english else "叠笺 Foldnote 将会议记录整理成会议纪要、行动清单与跟进邮件。支持复制、导出和历史记录。"),
        noscript="Enable JavaScript to use Foldnote." if english else "请启用 JavaScript 使用叠笺。",
    )


@app.get("/robots.txt", response_class=PlainTextResponse)
def robots():
    return f"User-agent: *\nDisallow: /api/\nSitemap: {public_origin()}/sitemap.xml\n"


@app.get("/sitemap.xml")
def sitemap():
    origin = escape(public_origin())
    xml = (f'<?xml version="1.0" encoding="UTF-8"?>'
           f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
           f'<url><loc>{origin}/</loc></url><url><loc>{origin}/?lang=en</loc></url></urlset>')
    return Response(xml, media_type="application/xml")


app.mount("/static", StaticFiles(directory=storage.ROOT / "web"), name="static")
