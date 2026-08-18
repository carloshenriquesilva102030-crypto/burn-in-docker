"""
app.py
Página inicial do painel Burn-in.

Execução:
    streamlit run frontend/app.py
"""

import streamlit as st

from frontend.api_client import listar_equipamentos, listar_jobs

st.set_page_config(
    page_title="Burn-in System",
    page_icon="🔥",
    layout="wide",
)

st.title("🔥 Sistema de Burn-in")
st.caption("Teste e validação de equipamentos de hardware")

st.divider()

# Verificação de conectividade com a API
equipamentos = listar_equipamentos()
jobs         = listar_jobs()

if equipamentos is None:
    st.error(
        "⚠️ Não foi possível conectar à API. "
        "Verifique se o backend está rodando em http://localhost:8000"
    )
    st.stop()

# Resumo geral
col1, col2, col3, col4 = st.columns(4)

col1.metric("Equipamentos", len(equipamentos))
col2.metric("Jobs totais",  len(jobs))
col3.metric(
    "Em execução",
    sum(1 for j in jobs if j["status"] == "EM_EXECUCAO"),
)
col4.metric(
    "Aprovados",
    sum(1 for j in jobs if j["status"] == "APROVADO"),
)

st.divider()

st.markdown("""
### Navegação

Use o menu à esquerda para acessar os painéis:

- **🖥️ Gerenciamento** — Equipamentos registrados, histórico de jobs, criar novo Burn-in
- **🔥 Execução** — Acompanhar um Burn-in em tempo real (CPU, RAM, temperatura, tensão)
""")

# Atalho rápido se houver job em execução
em_execucao = [j for j in jobs if j["status"] == "EM_EXECUCAO"]

if em_execucao:
    st.divider()
    st.subheader("⚡ Jobs em execução agora")

    for job in em_execucao:
        st.info(
            f"Job #{job['id']} — Equipamento #{job['equipamento_id']} — "
            f"{job['duracao_horas']}h — Iniciado: {job.get('iniciado_em', '—')}"
        )
        st.page_link("pages/2_execucao.py", label="📊 Acompanhar em tempo real")
