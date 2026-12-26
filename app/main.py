from dotenv import load_dotenv

load_dotenv()
from fastapi import FastAPI
from app.api.v1.query import router as query_router

app = FastAPI(title="Hybrid SQL + Document Assistant", version="1.0.0")
app.include_router(query_router)


@app.get("/health")
def health():
    return {"status": "ok"}