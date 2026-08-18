"""
database.py
Conexão com PostgreSQL e definição das tabelas via SQLAlchemy.

Tabelas:
    equipamentos  → máquinas registradas (identificadas por MAC)
    jobs          → execuções de burn-in (PENDENTE → EM_EXECUCAO → APROVADO/REPROVADO)
    testes        → resultado individual de cada teste dentro de um job (CPU, RAM, PSU...)
    metricas      → snapshots de monitoramento coletados durante o job
    eventos       → ocorrências notáveis durante o job (temperatura alta, falha, etc.)
"""

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean, Column, DateTime, Float,
    ForeignKey, Integer, JSON, String, Text,
    create_engine,
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

from backend.config import DATABASE_URL

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
Base = declarative_base()


def _now():
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Tabelas
# ---------------------------------------------------------------------------

class Equipamento(Base):
    __tablename__ = "equipamentos"

    id                  = Column(Integer, primary_key=True, index=True)
    mac_address         = Column(String, unique=True, nullable=False, index=True)
    serial              = Column(String, nullable=True)
    hostname            = Column(String, nullable=True)
    sistema_operacional = Column(String, nullable=True)
    cpu                 = Column(JSON, nullable=True)   # { modelo, nucleos_fisicos, nucleos_logicos, frequencia_mhz }
    ram                 = Column(JSON, nullable=True)   # { total_gb }
    discos              = Column(JSON, nullable=True)   # [ { dispositivo, mountpoint, total_gb } ]
    gpus                = Column(JSON, nullable=True)   # [ { modelo, memoria } ] | null
    criado_em           = Column(DateTime, default=_now)
    ultimo_contato      = Column(DateTime, default=_now)

    jobs = relationship("Job", back_populates="equipamento")


class Job(Base):
    __tablename__ = "jobs"

    id                    = Column(Integer, primary_key=True, index=True)
    equipamento_id        = Column(Integer, ForeignKey("equipamentos.id"), nullable=False)
    duracao_horas         = Column(Integer, nullable=False)           # 4 | 8 | 12 | 24
    status                = Column(String, default="PENDENTE")        # PENDENTE | EM_EXECUCAO | APROVADO | REPROVADO
    iniciado_em           = Column(DateTime, nullable=True)
    finalizado_em         = Column(DateTime, nullable=True)
    duracao_real_segundos = Column(Float, nullable=True)
    aprovado              = Column(Boolean, nullable=True)
    motivo_reprovacao     = Column(Text, nullable=True)
    criado_em             = Column(DateTime, default=_now)

    equipamento = relationship("Equipamento", back_populates="jobs")
    testes      = relationship("ResultadoTeste", back_populates="job")
    metricas    = relationship("Metrica", back_populates="job")
    eventos     = relationship("Evento", back_populates="job")


class ResultadoTeste(Base):
    """
    Resultado individual de um teste (CPU, RAM, PSU...) dentro de um Job.
    Segue o mesmo contrato do TestResult do agente.
    """
    __tablename__ = "resultados_testes"

    id       = Column(Integer, primary_key=True, index=True)
    job_id   = Column(Integer, ForeignKey("jobs.id"), nullable=False)
    nome     = Column(String, nullable=False)    # CPU | RAM | PSU | TEMPERATURA
    status   = Column(String, nullable=False)    # PASS | FAIL
    erros    = Column(JSON, nullable=True)       # lista de strings
    metricas = Column(JSON, nullable=True)       # dict com valores do teste

    job = relationship("Job", back_populates="testes")


class Metrica(Base):
    """
    Snapshot de monitoramento coletado a cada N segundos durante o job.
    Armazena CPU, RAM, temperatura e tensão quando disponíveis.
    """
    __tablename__ = "metricas"

    id           = Column(Integer, primary_key=True, index=True)
    job_id       = Column(Integer, ForeignKey("jobs.id"), nullable=False)
    timestamp    = Column(Float, nullable=False)
    cpu_percent  = Column(Float, nullable=True)
    ram_percent  = Column(Float, nullable=True)
    ram_usado_gb = Column(Float, nullable=True)
    temperaturas = Column(JSON, nullable=True)   # { "sensor": valor_celsius }
    tensoes      = Column(JSON, nullable=True)   # { "sensor": { "atual": V, "status": "ok|indisponivel|sem_suporte" } }

    job = relationship("Job", back_populates="metricas")


class Evento(Base):
    """
    Ocorrência notável durante o job: temperatura alta, falha de teste, etc.
    """
    __tablename__ = "eventos"

    id        = Column(Integer, primary_key=True, index=True)
    job_id    = Column(Integer, ForeignKey("jobs.id"), nullable=False)
    tipo      = Column(String, nullable=False)   # TEMPERATURA_ALTA | SMART_FAIL | TESTE_FALHOU | ...
    descricao = Column(Text, nullable=False)
    timestamp = Column(Float, nullable=False)
    critico   = Column(Boolean, default=False)

    job = relationship("Job", back_populates="eventos")


# ---------------------------------------------------------------------------
# Utilitários
# ---------------------------------------------------------------------------

def get_db():
    """Dependency do FastAPI para injetar sessão do banco."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def criar_tabelas():
    Base.metadata.create_all(bind=engine)
