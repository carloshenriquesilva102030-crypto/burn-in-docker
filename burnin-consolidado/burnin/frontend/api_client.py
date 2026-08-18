"""
api_client.py
Cliente HTTP do frontend para consumir a API Burn-in.
Usado pelos painéis Streamlit para ler e escrever dados.
"""

import os

import requests

API_BASE = os.getenv("BURNIN_API_URL", "http://localhost:8000")


def _get(path: str) -> dict | list | None:
    try:
        resp = requests.get(f"{API_BASE}{path}", timeout=5)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException:
        return None


def _post(path: str, payload: dict) -> dict | None:
    try:
        resp = requests.post(f"{API_BASE}{path}", json=payload, timeout=5)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException:
        return None


# ---------------------------------------------------------------------------
# Equipamentos
# ---------------------------------------------------------------------------

def listar_equipamentos() -> list[dict]:
    return _get("/equipamentos") or []


def buscar_equipamento(equipamento_id: int) -> dict | None:
    return _get(f"/equipamentos/{equipamento_id}")


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------

def listar_jobs() -> list[dict]:
    return _get("/jobs") or []


def buscar_job(job_id: int) -> dict | None:
    return _get(f"/jobs/{job_id}")


def status_job(job_id: int) -> dict | None:
    return _get(f"/jobs/{job_id}/status")


def criar_job(equipamento_id: int, duracao_horas: int) -> dict | None:
    return _post("/jobs", {"equipamento_id": equipamento_id, "duracao_horas": duracao_horas})


# ---------------------------------------------------------------------------
# Métricas e Eventos
# ---------------------------------------------------------------------------

def listar_metricas(job_id: int, limit: int = 60) -> list[dict]:
    return _get(f"/jobs/{job_id}/metricas?limit={limit}") or []


def listar_eventos(job_id: int) -> list[dict]:
    return _get(f"/jobs/{job_id}/eventos") or []
