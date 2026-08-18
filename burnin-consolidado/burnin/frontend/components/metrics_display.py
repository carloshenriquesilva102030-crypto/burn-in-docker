"""
metrics_display.py
Componentes Streamlit reutilizáveis para exibição de métricas.
"""

import streamlit as st


def status_badge(status: str) -> str:
    badges = {
        "APROVADO":    "🟢 APROVADO",
        "REPROVADO":   "🔴 REPROVADO",
        "EM_EXECUCAO": "🟡 EM EXECUÇÃO",
        "PENDENTE":    "⚪ PENDENTE",
        "PASS":        "🟢 PASS",
        "FAIL":        "🔴 FAIL",
    }
    return badges.get(status, status)


def card_metrica_sistema(metrica: dict | None):
    """Exibe CPU, RAM, temperatura e tensão em colunas."""
    if not metrica:
        st.info("Aguardando primeira coleta de métricas...")
        return

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        cpu = metrica.get("cpu_percent")
        st.metric("CPU", f"{cpu:.1f}%" if cpu is not None else "—")

    with col2:
        ram = metrica.get("ram_percent")
        gb  = metrica.get("ram_usado_gb")
        label = f"{ram:.1f}%" if ram is not None else "—"
        delta = f"{gb:.1f} GB usado" if gb is not None else None
        st.metric("RAM", label, delta=delta, delta_color="off")

    with col3:
        temps = metrica.get("temperaturas") or {}
        reais = {k: v for k, v in temps.items() if v is not None}
        if reais:
            max_temp = max(reais.values())
            sensor   = max(reais, key=reais.get)
            st.metric("Temperatura", f"{max_temp:.1f}°C", delta=sensor, delta_color="off")
        else:
            st.metric("Temperatura", "—", delta="sem sensor", delta_color="off")

    with col4:
        tensoes = metrica.get("tensoes") or {}
        reais_v = {k: v for k, v in tensoes.items()
                   if isinstance(v, dict) and v.get("status") == "real" and v.get("valor_volts")}
        if reais_v:
            primeiro = list(reais_v.values())[0]
            st.metric("Tensão", f"{primeiro['valor_volts']:.2f}V")
        else:
            st.metric("Tensão", "—", delta="indisponível", delta_color="off")


def card_resultado_teste(nome: str, resultado: dict | None):
    """Exibe o resultado de um teste individual."""
    if not resultado:
        st.info(f"Teste {nome}: aguardando...")
        return

    status = resultado.get("status", "")
    erros  = resultado.get("erros") or []

    if status == "PASS":
        st.success(f"✅ {nome}: PASS")
    else:
        st.error(f"❌ {nome}: FAIL")
        for erro in erros:
            st.caption(f"• {erro}")


def tabela_metricas(metricas: list[dict]):
    """Exibe as últimas métricas em tabela simples."""
    if not metricas:
        st.info("Nenhuma métrica coletada ainda.")
        return

    import pandas as pd

    rows = []
    for m in metricas:
        rows.append({
            "Tempo":        m.get("timestamp", ""),
            "CPU %":        m.get("cpu_percent"),
            "RAM %":        m.get("ram_percent"),
            "RAM (GB)":     m.get("ram_usado_gb"),
        })

    df = pd.DataFrame(rows)
    st.dataframe(df, use_container_width=True, hide_index=True)
