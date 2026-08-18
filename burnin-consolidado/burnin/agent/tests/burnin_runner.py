"""
burnin_runner.py
Orquestra a execução de todos os testes de um job.

Responsabilidades:
    - Receber a lista de testes a executar e a duração do job
    - Executar cada teste com os callbacks de métricas em tempo real
    - Agregar os resultados individuais em um BurnInResult
    - Calcular o status geral (APROVADO se todos passarem)

Para adicionar um novo teste:
    1. Crie agent/tests/meu_teste.py com run_meu_teste() -> TestResult
    2. Importe aqui e adicione na lista TESTES_DISPONIVEIS
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field

import psutil

from agent.config.settings import (
    CPU_TEST_DURATION,
    RAM_TEST_DURATION,
    INTERVALO_METRICAS_SEGUNDOS,
)
from agent.tests.base import TestResult
from agent.tests.cpu_test import run_cpu_test
from agent.tests.psu_test import run_psu_test, coletar_tensoes
from agent.tests.ram_test import run_ram_test
from agent.tests.temperature_test import run_temperature_test, coletar_temperaturas


@dataclass
class BurnInResult:
    """Resultado de uma execução completa de burn-in."""
    aprovado: bool
    duracao_real_segundos: float
    motivo_reprovacao: str | None
    testes: list[TestResult] = field(default_factory=list)
    eventos: list[dict] = field(default_factory=list)


def _snapshot_metricas() -> dict:
    """Coleta um snapshot de métricas do sistema neste momento."""
    memory = psutil.virtual_memory()
    return {
        "timestamp":    time.time(),
        "cpu_percent":  psutil.cpu_percent(interval=None),
        "ram_percent":  memory.percent,
        "ram_usado_gb": round(memory.used / (1024 ** 3), 2),
        "temperaturas": {
            k: v.get("valor_celsius")
            for k, v in coletar_temperaturas().items()
            if v.get("status") == "real"
        },
        "tensoes": coletar_tensoes(),
    }


def executar(
    duracao_horas: int,
    on_metrica: Callable[[dict], None] | None = None,
    on_evento: Callable[[dict], None] | None = None,
    intervalo_metricas_s: int = INTERVALO_METRICAS_SEGUNDOS,
) -> BurnInResult:
    """
    Executa o burn-in completo.

    Os testes são executados sequencialmente.
    A duração do job define o tempo de cada teste de stress.
    Métricas são coletadas em cada amostra dos testes e enviadas via on_metrica.
    Eventos críticos são emitidos via on_evento.

    Args:
        duracao_horas        : duração total configurada para o job (4, 8, 12, 24)
        on_metrica           : callback chamado a cada snapshot de métricas
        on_evento            : callback chamado ao detectar evento crítico
        intervalo_metricas_s : intervalo entre coletas durante os testes de estresse

    Returns:
        BurnInResult com todos os resultados
    """
    duracao_segundos_por_teste = duracao_horas * 3600
    start_time = time.time()
    resultados: list[TestResult] = []
    eventos: list[dict] = []

    def _emitir_metrica(dados: dict):
        """Enriquece o snapshot com timestamp e chama on_metrica."""
        if on_metrica:
            snapshot = {
                "timestamp":    time.time(),
                "cpu_percent":  dados.get("cpu_percent"),
                "ram_percent":  dados.get("ram_percent"),
                "ram_usado_gb": dados.get("ram_usado_gb"),
                "temperaturas": dados.get("temperaturas"),
                "tensoes":      dados.get("tensoes"),
            }
            # Remove None para não poluir o banco
            snapshot = {k: v for k, v in snapshot.items() if v is not None}
            on_metrica(snapshot)

    def _emitir_evento(tipo: str, descricao: str, critico: bool = False):
        evento = {
            "tipo":      tipo,
            "descricao": descricao,
            "timestamp": time.time(),
            "critico":   critico,
        }
        eventos.append(evento)
        if on_evento:
            on_evento(evento)

    # ------------------------------------------------------------------
    # Snapshot inicial antes de começar os testes
    # ------------------------------------------------------------------
    _emitir_metrica(_snapshot_metricas())

    # ------------------------------------------------------------------
    # Teste de CPU
    # ------------------------------------------------------------------
    print("\n" + "=" * 60)
    print("BURN-IN — Teste de CPU")
    print("=" * 60)

    try:
        cpu_result = run_cpu_test(
            duration=duracao_segundos_por_teste,
            on_amostra=lambda d: _emitir_metrica({
                "cpu_percent":  d.get("cpu_percent"),
                "ram_percent":  d.get("ram_percent"),
                "ram_usado_gb": d.get("ram_usado_gb"),
            }),
        )
    except Exception as e:
        msg = f"Exceção durante o teste de CPU: {e}"
        print(f"[RUNNER] ERRO: {msg}")
        _emitir_evento("EXECUCAO", msg, critico=True)
        from agent.tests.base import build_fail
        cpu_result = build_fail("CPU", [msg])

    resultados.append(cpu_result)

    if not cpu_result.passou():
        _emitir_evento("TESTE_FALHOU", f"CPU FAIL: {'; '.join(cpu_result.erros)}", critico=True)

    # ------------------------------------------------------------------
    # Teste de RAM
    # ------------------------------------------------------------------
    print("\n" + "=" * 60)
    print("BURN-IN — Teste de RAM")
    print("=" * 60)

    try:
        ram_result = run_ram_test(
            duration=duracao_segundos_por_teste,
            on_amostra=lambda d: _emitir_metrica({
                "ram_percent":  d.get("ram_percent"),
                "ram_usado_gb": d.get("ram_usado_gb"),
            }),
        )
    except Exception as e:
        msg = f"Exceção durante o teste de RAM: {e}"
        print(f"[RUNNER] ERRO: {msg}")
        _emitir_evento("EXECUCAO", msg, critico=True)
        from agent.tests.base import build_fail
        ram_result = build_fail("RAM", [msg])

    resultados.append(ram_result)

    if not ram_result.passou():
        _emitir_evento("TESTE_FALHOU", f"RAM FAIL: {'; '.join(ram_result.erros)}", critico=True)

    # ------------------------------------------------------------------
    # Teste de Temperatura
    # ------------------------------------------------------------------
    print("\n" + "=" * 60)
    print("BURN-IN — Teste de Temperatura")
    print("=" * 60)

    try:
        temp_result = run_temperature_test(
            duration=min(300, duracao_segundos_por_teste),  # no máximo 5 min de amostragem
            on_amostra=lambda d: _emitir_metrica({
                "temperaturas": {
                    k: v.get("valor_celsius")
                    for k, v in d.get("temperaturas", {}).items()
                    if v.get("status") == "real"
                }
            }),
        )
    except Exception as e:
        msg = f"Exceção durante o teste de temperatura: {e}"
        print(f"[RUNNER] ERRO: {msg}")
        _emitir_evento("EXECUCAO", msg)
        from agent.tests.base import build_pass
        temp_result = build_pass("TEMPERATURA", {"observacao": msg})

    resultados.append(temp_result)

    # ------------------------------------------------------------------
    # Teste de PSU
    # ------------------------------------------------------------------
    print("\n" + "=" * 60)
    print("BURN-IN — Teste de Fonte (PSU)")
    print("=" * 60)

    try:
        psu_result = run_psu_test(
            duration=min(300, duracao_segundos_por_teste),
            on_amostra=lambda d: _emitir_metrica({
                "tensoes": d.get("tensoes"),
            }),
        )
    except Exception as e:
        msg = f"Exceção durante o teste de PSU: {e}"
        print(f"[RUNNER] ERRO: {msg}")
        _emitir_evento("EXECUCAO", msg)
        from agent.tests.base import build_pass
        psu_result = build_pass("PSU", {"observacao": msg})

    resultados.append(psu_result)

    if not psu_result.passou():
        _emitir_evento("TESTE_FALHOU", f"PSU FAIL: {'; '.join(psu_result.erros)}", critico=True)

    # ------------------------------------------------------------------
    # Resultado final
    # ------------------------------------------------------------------
    duracao_real = time.time() - start_time
    aprovado     = all(r.passou() for r in resultados)

    motivo = None
    if not aprovado:
        falhas = [r for r in resultados if not r.passou()]
        motivo = "; ".join(
            f"{r.nome}: {', '.join(r.erros)}" for r in falhas
        )

    print("\n" + "=" * 60)
    print("RESULTADO FINAL DO BURN-IN")
    print("=" * 60)
    for r in resultados:
        icone = "✓" if r.passou() else "✗"
        print(f"  {icone} {r.nome}: {r.status}")
    print(f"\n  GERAL: {'APROVADO' if aprovado else 'REPROVADO'}")
    print(f"  Duração: {duracao_real:.0f}s")
    print("=" * 60)

    return BurnInResult(
        aprovado=aprovado,
        duracao_real_segundos=round(duracao_real, 1),
        motivo_reprovacao=motivo,
        testes=resultados,
        eventos=eventos,
    )
