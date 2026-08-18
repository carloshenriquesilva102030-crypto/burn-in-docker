"""
test_api.py
Testes automatizados da API FastAPI usando TestClient (sem banco real).

Executar:
    pytest tests/test_api.py -v

Usa banco SQLite em memória para não precisar de PostgreSQL nos testes.
A variável DATABASE_URL deve ser definida ANTES de qualquer import do backend.
Use: pytest tests/test_api.py -v
"""

import sys
import os

# CRÍTICO: definir DATABASE_URL antes de qualquer import do backend
os.environ["DATABASE_URL"] = "sqlite:///./test_burnin.db"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect as sa_inspect
from sqlalchemy.orm import sessionmaker

# Agora importamos — a config vai ler a variável corretamente
from backend.database import Base, get_db
from backend.main import app

# Engine SQLite em arquivo temporário para os testes
engine_test = create_engine("sqlite:///./test_burnin.db", connect_args={"check_same_thread": False})
SessionTest = sessionmaker(bind=engine_test, autocommit=False, autoflush=False)

# Cria todas as tabelas
Base.metadata.create_all(bind=engine_test)


def override_get_db():
    db = SessionTest()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


def teardown_module(module):
    """Remove o banco de teste após o módulo terminar."""
    Base.metadata.drop_all(bind=engine_test)
    if os.path.exists("./test_burnin.db"):
        os.remove("./test_burnin.db")


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

class TestHealth:
    def test_health_ok(self):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"


# ---------------------------------------------------------------------------
# Equipamentos
# ---------------------------------------------------------------------------

EQUIPAMENTO_PAYLOAD = {
    "mac_address": "AA:BB:CC:DD:EE:FF",
    "hostname": "maquina-teste",
    "sistema_operacional": "Linux 6.1",
    "cpu": {"modelo": "Intel i7", "nucleos_logicos": 8},
    "ram": {"total_gb": 16.0},
    "discos": [{"dispositivo": "/dev/sda", "total_gb": 500.0}],
}


class TestEquipamentos:
    def test_registrar_equipamento(self):
        resp = client.post("/equipamentos", json=EQUIPAMENTO_PAYLOAD)
        assert resp.status_code == 201
        data = resp.json()
        assert data["mac_address"] == "AA:BB:CC:DD:EE:FF"
        assert data["id"] is not None

    def test_registrar_mesmo_mac_atualiza(self):
        client.post("/equipamentos", json=EQUIPAMENTO_PAYLOAD)
        payload2 = {**EQUIPAMENTO_PAYLOAD, "hostname": "maquina-atualizada"}
        resp = client.post("/equipamentos", json=payload2)
        assert resp.status_code == 201
        assert resp.json()["hostname"] == "maquina-atualizada"

    def test_listar_equipamentos(self):
        resp = client.get("/equipamentos")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_buscar_equipamento_existente(self):
        r = client.post("/equipamentos", json=EQUIPAMENTO_PAYLOAD)
        eq_id = r.json()["id"]
        resp = client.get(f"/equipamentos/{eq_id}")
        assert resp.status_code == 200

    def test_buscar_equipamento_inexistente(self):
        resp = client.get("/equipamentos/99999")
        assert resp.status_code == 404

    def test_job_pendente_sem_job(self):
        r = client.post("/equipamentos", json=EQUIPAMENTO_PAYLOAD)
        eq_id = r.json()["id"]
        resp = client.get(f"/equipamentos/{eq_id}/job-pendente")
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------

@pytest.fixture
def equipamento_id():
    resp = client.post("/equipamentos", json={
        **EQUIPAMENTO_PAYLOAD,
        "mac_address": "11:22:33:44:55:66",
    })
    return resp.json()["id"]


class TestJobs:
    def test_criar_job_valido(self, equipamento_id):
        resp = client.post("/jobs", json={
            "equipamento_id": equipamento_id,
            "duracao_horas": 8,
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["status"] == "PENDENTE"
        assert data["duracao_horas"] == 8

    def test_criar_job_duracao_invalida(self, equipamento_id):
        resp = client.post("/jobs", json={
            "equipamento_id": equipamento_id,
            "duracao_horas": 6,
        })
        assert resp.status_code == 400

    def test_criar_job_equipamento_inexistente(self):
        resp = client.post("/jobs", json={
            "equipamento_id": 99999,
            "duracao_horas": 4,
        })
        assert resp.status_code == 404

    def test_iniciar_job(self, equipamento_id):
        job = client.post("/jobs", json={
            "equipamento_id": equipamento_id,
            "duracao_horas": 4,
        }).json()

        resp = client.post(f"/jobs/{job['id']}/iniciar", json={})
        assert resp.status_code == 200
        assert resp.json()["status"] == "EM_EXECUCAO"

    def test_nao_iniciar_job_ja_em_execucao(self, equipamento_id):
        job = client.post("/jobs", json={
            "equipamento_id": equipamento_id,
            "duracao_horas": 4,
        }).json()

        client.post(f"/jobs/{job['id']}/iniciar", json={})
        resp = client.post(f"/jobs/{job['id']}/iniciar", json={})
        assert resp.status_code == 400

    def test_finalizar_job_aprovado(self, equipamento_id):
        job = client.post("/jobs", json={
            "equipamento_id": equipamento_id,
            "duracao_horas": 4,
        }).json()

        client.post(f"/jobs/{job['id']}/iniciar", json={})

        resp = client.post(f"/jobs/{job['id']}/finalizar", json={
            "aprovado": True,
            "duracao_real_segundos": 14400.0,
            "testes": [
                {"nome": "CPU", "status": "PASS", "erros": [], "metricas": {"cpu_average": 98.0}},
                {"nome": "RAM", "status": "PASS", "erros": [], "metricas": {"ram_max": 65.0}},
            ],
        })
        assert resp.status_code == 200
        assert resp.json()["status"] == "APROVADO"

    def test_finalizar_job_reprovado(self, equipamento_id):
        job = client.post("/jobs", json={
            "equipamento_id": equipamento_id,
            "duracao_horas": 4,
        }).json()

        client.post(f"/jobs/{job['id']}/iniciar", json={})

        resp = client.post(f"/jobs/{job['id']}/finalizar", json={
            "aprovado": False,
            "duracao_real_segundos": 3600.0,
            "motivo_reprovacao": "CPU média abaixo do esperado",
            "testes": [],
        })
        assert resp.status_code == 200
        assert resp.json()["status"] == "REPROVADO"


# ---------------------------------------------------------------------------
# Métricas e Eventos
# ---------------------------------------------------------------------------

@pytest.fixture
def job_em_execucao(equipamento_id):
    job = client.post("/jobs", json={
        "equipamento_id": equipamento_id,
        "duracao_horas": 4,
    }).json()
    client.post(f"/jobs/{job['id']}/iniciar", json={})
    return job["id"]


class TestMetricasEventos:
    def test_enviar_metrica(self, job_em_execucao):
        resp = client.post(f"/jobs/{job_em_execucao}/metricas", json={
            "timestamp": 1000.0,
            "cpu_percent": 78.5,
            "ram_percent": 62.3,
            "ram_usado_gb": 9.8,
            "temperaturas": {"coretemp_core_0": 65.0},
        })
        assert resp.status_code == 201
        assert resp.json()["cpu_percent"] == 78.5

    def test_listar_metricas(self, job_em_execucao):
        client.post(f"/jobs/{job_em_execucao}/metricas", json={
            "timestamp": 2000.0,
            "cpu_percent": 90.0,
        })
        resp = client.get(f"/jobs/{job_em_execucao}/metricas")
        assert resp.status_code == 200
        assert len(resp.json()) >= 1

    def test_enviar_evento(self, job_em_execucao):
        resp = client.post(f"/jobs/{job_em_execucao}/eventos", json={
            "tipo": "TEMPERATURA_ALTA",
            "descricao": "CPU atingiu 88°C",
            "timestamp": 3000.0,
            "critico": False,
        })
        assert resp.status_code == 201
        assert resp.json()["tipo"] == "TEMPERATURA_ALTA"

    def test_status_job(self, job_em_execucao):
        resp = client.get(f"/jobs/{job_em_execucao}/status")
        assert resp.status_code == 200
        data = resp.json()
        assert "job" in data
        assert "total_metricas" in data
        assert "total_eventos" in data
