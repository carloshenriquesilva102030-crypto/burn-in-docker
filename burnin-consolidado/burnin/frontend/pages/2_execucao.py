"""
2_execucao.py
Painel de acompanhamento de um Burn-in em execução em tempo real.

Atualiza automaticamente via st.rerun a cada 5 segundos enquanto o job
estiver EM_EXECUCAO.

Mostra:
    STATUS: teste atual, status, tempo decorrido, tempo restante, progresso
    MONITORAMENTO: CPU, RAM, temperatura, tensão
    RESULTADOS: erros, alertas, última atualização
    HISTÓRICO: últimas métricas em tabela
    EVENTOS: lista de eventos registrados
"""

import time
from datetime import datetime, timezone

import streamlit as st

from frontend.api_client import (
    listar_eventos,
    listar_metricas,
    listar_jobs,
    status_job,
)
from frontend.components.metrics_display import (
    card_metrica_sistema,
    card_resultado_teste,
    status_badge,
    tabela_metricas,
)

st.set_page_config(
    page_title="Execução — Burn-in",
    page_icon="🔥",
    layout="wide",
)

st.title("🔥 Burn-in em Execução")

# ---------------------------------------------------------------------------
# Seleção do job
# ---------------------------------------------------------------------------

jobs = listar_jobs()
jobs_ativos = [j for j in jobs if j["status"] in ("EM_EXECUCAO", "PENDENTE")]

if not jobs_ativos:
    st.info("Nenhum job em execução no momento.")
    st.caption("Crie um job no painel de Gerenciamento e inicie o agent na máquina alvo.")
    st.stop()

job_opcoes = {
    f"Job #{j['id']} — Equip. #{j['equipamento_id']} — {j['duracao_horas']}h — {j['status']}": j["id"]
    for j in jobs_ativos
}

job_selecionado_label = st.selectbox("Selecione o job", options=list(job_opcoes.keys()))
job_id = job_opcoes[job_selecionado_label]

# ---------------------------------------------------------------------------
# Dados em tempo real
# ---------------------------------------------------------------------------

status = status_job(job_id)

if not status:
    st.error("Não foi possível obter o status do job. Verifique se a API está disponível.")
    st.stop()

job        = status["job"]
metrica    = status.get("ultima_metrica")
testes     = status.get("testes") or []
total_ev   = status.get("total_eventos", 0)
ev_criticos = status.get("eventos_criticos", 0)

# ---------------------------------------------------------------------------
# STATUS
# ---------------------------------------------------------------------------

st.subheader("Status")

col1, col2, col3, col4 = st.columns(4)

with col1:
    st.metric("Status", status_badge(job["status"]))

with col2:
    iniciado = job.get("iniciado_em")
    if iniciado:
        try:
            inicio_dt = datetime.fromisoformat(iniciado.replace("Z", "+00:00"))
            elapsed   = int((datetime.now(timezone.utc) - inicio_dt).total_seconds())
            hh, mm, ss = elapsed // 3600, (elapsed % 3600) // 60, elapsed % 60
            st.metric("Tempo decorrido", f"{hh:02d}:{mm:02d}:{ss:02d}")

            duracao_total_s = job["duracao_horas"] * 3600
            restante        = max(0, duracao_total_s - elapsed)
            rh, rm, rs      = restante // 3600, (restante % 3600) // 60, restante % 60
        except Exception:
            elapsed = 0
            duracao_total_s = job["duracao_horas"] * 3600
            restante = duracao_total_s
            rh, rm, rs = restante // 3600, (restante % 3600) // 60, restante % 60
    else:
        elapsed = 0
        duracao_total_s = job["duracao_horas"] * 3600
        restante = duracao_total_s
        rh, rm, rs = int(restante) // 3600, (int(restante) % 3600) // 60, int(restante) % 60
        st.metric("Tempo decorrido", "—")

with col3:
    st.metric("Tempo restante", f"{rh:02d}:{rm:02d}:{rs:02d}")

with col4:
    if duracao_total_s > 0:
        pct = min(100, int(elapsed / duracao_total_s * 100))
    else:
        pct = 0
    st.metric("Progresso", f"{pct}%")

st.progress(pct / 100)

# ---------------------------------------------------------------------------
# MONITORAMENTO
# ---------------------------------------------------------------------------

st.divider()
st.subheader("Monitoramento")

card_metrica_sistema(metrica)

# ---------------------------------------------------------------------------
# RESULTADOS DOS TESTES
# ---------------------------------------------------------------------------

st.divider()
st.subheader("Resultados dos Testes")

if testes:
    cols = st.columns(len(testes))
    for i, teste in enumerate(testes):
        with cols[i]:
            card_resultado_teste(teste["nome"], teste)
else:
    st.info("Testes ainda não concluídos.")

col1, col2, col3 = st.columns(3)
col1.metric("Erros encontrados", ev_criticos)
col2.metric("Total de eventos",  total_ev)
col3.metric("Última atualização", "agora")

# ---------------------------------------------------------------------------
# HISTÓRICO DE MÉTRICAS
# ---------------------------------------------------------------------------

st.divider()
st.subheader("Histórico de Métricas (últimas 60 coletas)")

metricas = listar_metricas(job_id, limit=60)
tabela_metricas(metricas)

# ---------------------------------------------------------------------------
# EVENTOS
# ---------------------------------------------------------------------------

st.divider()
st.subheader("Eventos")

eventos = listar_eventos(job_id)

if not eventos:
    st.success("Nenhum evento registrado.")
else:
    for ev in reversed(eventos):
        tipo     = ev.get("tipo", "")
        descricao = ev.get("descricao", "")
        critico  = ev.get("critico", False)

        if critico:
            st.error(f"🔴 [{tipo}] {descricao}")
        else:
            st.warning(f"🟡 [{tipo}] {descricao}")

# ---------------------------------------------------------------------------
# Auto-refresh enquanto EM_EXECUCAO
# ---------------------------------------------------------------------------

if job["status"] == "EM_EXECUCAO":
    st.caption("🔄 Atualizando automaticamente a cada 5 segundos...")
    time.sleep(5)
    st.rerun()
else:
    status_final = status_badge(job["status"])
    if job["status"] == "APROVADO":
        st.success(f"✅ Burn-in concluído: {status_final}")
    else:
        motivo = job.get("motivo_reprovacao") or "Verifique os eventos e resultados acima."
        st.error(f"❌ Burn-in concluído: {status_final}\n\nMotivo: {motivo}")
