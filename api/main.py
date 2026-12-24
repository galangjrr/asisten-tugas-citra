import os
from contextlib import asynccontextmanager
from urllib.parse import urlsplit
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from api.routes import router
from tools.errors import LOG_FILE, explain_validation, log_error
from tools.gemini_client import get_active_models
from tools.storage_cleaner import clean_storage_by_age


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Pembersihan otomatis berkas kadaluarsa (> 24 jam) saat server menyala
    clean_storage_by_age(max_age_hours=24)
    # Pra-tarik katalog model aktif dari Google
    try:
        await get_active_models("generation")
    except Exception:
        pass
    yield


app = FastAPI(
    title="Asisten Tugas Citra API",
    description="Asisten Penulisan Tugas Kuliah Berbasis Bukti Ilmiah Nyata",
    version="1.0.0",
    lifespan=lifespan
)

app.include_router(router)


@app.exception_handler(RequestValidationError)
async def explain_invalid_input(request, exc):
    return JSONResponse({"detail": explain_validation(exc.errors())}, status_code=422)


# Galat yang tidak diduga tetap dibalas sebagai pesan yang bisa dibaca, rinciannya masuk log
@app.exception_handler(Exception)
async def explain_crash(request, exc):
    log_error(f"{request.method} {request.url.path}", exc)
    if isinstance(exc, OSError) and exc.errno == 28:
        detail = "Ruang disk di laptop penuh, jadi berkas gagal disimpan. Kosongkan sedikit ruang lalu coba lagi."
    else:
        detail = f"Ada galat di dalam aplikasi, bukan salah isianmu. Coba sekali lagi. Rincian dicatat di {LOG_FILE}."
    return JSONResponse({"detail": detail}, status_code=500)


# Halaman aplikasi selalu satu origin dengan API. Tanpa cek ini, situs lain di browser bisa mengirim berkas
# ke port lokal dan menghabiskan kuota Gemini walaupun tidak bisa membaca balasannya.
@app.middleware("http")
async def reject_foreign_origin(request, call_next):
    origin = request.headers.get("origin")
    if origin and urlsplit(origin).netloc != request.headers.get("host"):
        return JSONResponse({"detail": "Permintaan dari situs lain ditolak."}, status_code=403)
    return await call_next(request)


# Tanpa Cache-Control, browser dan Electron memakai theme.css atau app.js lama setelah aplikasi diperbarui.
# no-cache tetap menyimpan salinan, tapi selalu dicek ulang ke server dan dibalas 304 jika tidak berubah.
@app.middleware("http")
async def revalidate_frontend(request, call_next):
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response

STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")

if os.path.exists(STATIC_DIR):
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/")
    async def serve_index():
        return FileResponse(os.path.join(STATIC_DIR, "index.html"))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api.main:app", host="127.0.0.1", port=8000, reload=True)
