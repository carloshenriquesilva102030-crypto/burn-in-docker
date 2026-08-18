"""
main.py
Ponto de entrada da API Burn-in.

Execução:
    uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
"""

from fastapi import FastAPI

from backend.config import API_DESCRIPTION, API_TITLE, API_VERSION
from backend.database import criar_tabelas
from backend.routes import equipamentos, jobs, metricas

app = FastAPI(
    title=API_TITLE,
    description=API_DESCRIPTION,
    version=API_VERSION,
)


@app.on_event("startup")
def startup():
    criar_tabelas()


@app.get("/health")
def health():
    return {"status": "ok", "version": API_VERSION}


app.include_router(equipamentos.router, prefix="/equipamentos", tags=["Equipamentos"])
app.include_router(jobs.router,         prefix="/jobs",         tags=["Jobs"])
app.include_router(metricas.router,     prefix="/jobs",         tags=["Métricas e Eventos"])
