"""
routes/jobs.py
Criação, controle e finalização de jobs de burn-in.
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import Equipamento, Job, Metrica, Evento, ResultadoTeste, get_db
from backend.models.schemas import (
    JobCreate, JobFinalizar, JobOut, JobStatusOut,
    MetricaOut, ResultadoTesteOut,
)

router = APIRouter()


@router.post("", response_model=JobOut, status_code=201)
def criar_job(payload: JobCreate, db: Session = Depends(get_db)):
    """Operador cria um job de burn-in para um equipamento."""
    if payload.duracao_horas not in (4, 8, 12, 24):
        raise HTTPException(
            status_code=400,
            detail="Duração deve ser 4, 8, 12 ou 24 horas.",
        )

    eq = db.query(Equipamento).filter(Equipamento.id == payload.equipamento_id).first()
    if not eq:
        raise HTTPException(status_code=404, detail="Equipamento não encontrado.")

    job = Job(
        equipamento_id=payload.equipamento_id,
        duracao_horas=payload.duracao_horas,
        status="PENDENTE",
        criado_em=datetime.now(timezone.utc),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


@router.get("", response_model=list[JobOut])
def listar_jobs(db: Session = Depends(get_db)):
    return db.query(Job).order_by(Job.id.desc()).all()


@router.get("/{job_id}", response_model=JobOut)
def buscar_job(job_id: int, db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job não encontrado.")
    return job


@router.get("/{job_id}/status", response_model=JobStatusOut)
def status_job(job_id: int, db: Session = Depends(get_db)):
    """
    Endpoint de polling do frontend para acompanhar execução em tempo real.
    Retorna o job, a última métrica, contadores e resultados de testes.
    """
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job não encontrado.")

    ultima_metrica = (
        db.query(Metrica)
        .filter(Metrica.job_id == job_id)
        .order_by(Metrica.timestamp.desc())
        .first()
    )

    total_metricas   = db.query(Metrica).filter(Metrica.job_id == job_id).count()
    total_eventos    = db.query(Evento).filter(Evento.job_id == job_id).count()
    eventos_criticos = db.query(Evento).filter(Evento.job_id == job_id, Evento.critico == True).count()
    testes           = db.query(ResultadoTeste).filter(ResultadoTeste.job_id == job_id).all()

    return JobStatusOut(
        job=job,
        ultima_metrica=ultima_metrica,
        total_metricas=total_metricas,
        total_eventos=total_eventos,
        eventos_criticos=eventos_criticos,
        testes=[ResultadoTesteOut.model_validate(t) for t in testes],
    )


@router.post("/{job_id}/iniciar", response_model=JobOut)
def iniciar_job(job_id: int, db: Session = Depends(get_db)):
    """Agent chama quando começa a executar os testes."""
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job não encontrado.")
    if job.status != "PENDENTE":
        raise HTTPException(
            status_code=400,
            detail=f"Job já está com status '{job.status}'.",
        )

    job.status      = "EM_EXECUCAO"
    job.iniciado_em = datetime.now(timezone.utc)
    db.commit()
    db.refresh(job)
    return job


@router.post("/{job_id}/finalizar", response_model=JobOut)
def finalizar_job(job_id: int, payload: JobFinalizar, db: Session = Depends(get_db)):
    """
    Agent chama ao terminar todos os testes.
    Salva os resultados individuais de cada teste.
    """
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job não encontrado.")
    if job.status != "EM_EXECUCAO":
        raise HTTPException(
            status_code=400,
            detail=f"Job não está em execução (status: '{job.status}').",
        )

    job.status                = "APROVADO" if payload.aprovado else "REPROVADO"
    job.aprovado              = payload.aprovado
    job.motivo_reprovacao     = payload.motivo_reprovacao
    job.duracao_real_segundos = payload.duracao_real_segundos
    job.finalizado_em         = datetime.now(timezone.utc)

    # Salva resultados individuais dos testes
    for teste_dict in payload.testes:
        resultado = ResultadoTeste(
            job_id=job_id,
            nome=teste_dict.get("nome", ""),
            status=teste_dict.get("status", ""),
            erros=teste_dict.get("erros", []),
            metricas=teste_dict.get("metricas", {}),
        )
        db.add(resultado)

    db.commit()
    db.refresh(job)
    return job
