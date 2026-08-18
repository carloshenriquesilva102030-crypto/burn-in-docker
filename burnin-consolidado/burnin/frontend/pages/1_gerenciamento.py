"""
1_gerenciamento.py
Painel de gerenciamento de equipamentos e jobs.

Permite:
    - Visualizar todos os equipamentos registrados
    - Ver jobs de cada equipamento (histórico, status, duração)
    - Criar novo job de burn-in para um equipamento
    - Navegar para o painel de execução de um job EM_EXECUCAO
"""

import streamlit as st

from frontend.api_client import (
    criar_job,
    listar_equipamentos,
    listar_jobs,
)
from frontend.components.metrics_display import status_badge

st.set_page_config(
    page_title="Gerenciamento — Burn-in",
    page_icon="🖥️",
    layout="wide",
)

st.title("🖥️ Gerenciamento de Equipamentos")

# ---------------------------------------------------------------------------
# Equipamentos registrados
# ---------------------------------------------------------------------------

equipamentos = listar_equipamentos()

if not equipamentos:
    st.info(
        "Nenhum equipamento registrado ainda. "
        "Inicie o agent em uma máquina para registrá-la automaticamente."
    )
    st.stop()

st.subheader(f"Equipamentos ({len(equipamentos)})")

for eq in equipamentos:
    cpu_info = eq.get("cpu") or {}
    ram_info = eq.get("ram") or {}

    with st.expander(
        f"🖥️  {eq.get('hostname', 'sem hostname')}  —  MAC: {eq.get('mac_address', '—')}",
        expanded=False,
    ):
        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.metric("ID", eq["id"])

        with col2:
            st.metric("CPU", cpu_info.get("modelo", "—"))

        with col3:
            st.metric("RAM", f"{ram_info.get('total_gb', '—')} GB")

        with col4:
            st.metric("SO", eq.get("sistema_operacional", "—"))

        st.caption(f"Serial: {eq.get('serial') or 'N/A'}  |  Último contato: {eq.get('ultimo_contato', '—')}")

        st.divider()

        # Criar novo job
        st.markdown("**Criar novo Burn-in**")
        duracao = st.selectbox(
            "Duração",
            options=[4, 8, 12, 24],
            format_func=lambda h: f"{h} horas",
            key=f"duracao_{eq['id']}",
        )

        if st.button("▶ Criar Job", key=f"criar_{eq['id']}", type="primary"):
            resultado = criar_job(eq["id"], duracao)
            if resultado:
                st.success(f"Job #{resultado['id']} criado com sucesso! Aguardando o agent iniciar.")
            else:
                st.error("Erro ao criar job. Verifique se a API está disponível.")

# ---------------------------------------------------------------------------
# Todos os jobs
# ---------------------------------------------------------------------------

st.divider()
st.subheader("Histórico de Jobs")

jobs = listar_jobs()

if not jobs:
    st.info("Nenhum job registrado.")
else:
    # Resumo por status
    total      = len(jobs)
    aprovados  = sum(1 for j in jobs if j["status"] == "APROVADO")
    reprovados = sum(1 for j in jobs if j["status"] == "REPROVADO")
    execucao   = sum(1 for j in jobs if j["status"] == "EM_EXECUCAO")
    pendentes  = sum(1 for j in jobs if j["status"] == "PENDENTE")

    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Total", total)
    col2.metric("Aprovados", aprovados)
    col3.metric("Reprovados", reprovados)
    col4.metric("Em execução", execucao)
    col5.metric("Pendentes", pendentes)

    st.divider()

    for job in jobs:
        status = job["status"]

        col1, col2, col3, col4, col5 = st.columns([1, 2, 2, 2, 2])

        col1.write(f"**#{job['id']}**")
        col2.write(status_badge(status))
        col3.write(f"Equip. #{job['equipamento_id']}")
        col4.write(f"{job['duracao_horas']}h")
        col5.write(job.get("iniciado_em") or job.get("criado_em") or "—")

        if status == "EM_EXECUCAO":
            st.page_link(
                "pages/2_execucao.py",
                label=f"📊 Acompanhar Job #{job['id']} em tempo real",
            )

        st.divider()
