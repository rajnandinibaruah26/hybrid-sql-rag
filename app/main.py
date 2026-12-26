from dotenv import load_dotenv

load_dotenv()

from contextlib import asynccontextmanager
from fastapi import FastAPI

from app.api.v1.audit import router as audit_router
from app.api.v1.query import router as query_router
from app.services.telemetry import flush_telemetry


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    flush_telemetry()


app = FastAPI(
    title="Hybrid SQL + Document Assistant",
    version="2.0.0",
    lifespan=lifespan,
)
app.include_router(query_router)
app.include_router(audit_router)


@app.get("/health")
def health():
    return {"status": "ok"}