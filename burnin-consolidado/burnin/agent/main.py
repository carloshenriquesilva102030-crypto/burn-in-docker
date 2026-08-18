"""
main.py
Ponto de entrada do Burn-in Agent.

Uso:
    python -m agent.main --api http://192.168.1.100:8000

Fluxo:
    1. Coleta hardware da máquina
    2. Registra na API central
    3. Aguarda um job ser atribuído (polling)
    4. Inicia o job
    5. Executa os testes (CPU, RAM, Temperatura, PSU)
    6. Envia métricas e eventos em tempo real durante a execução
    7. Finaliza o job com o resultado (APROVADO/REPROVADO)
"""

import argparse
import json
import sys

from agent import collector
from agent.reporter import APIClient
from agent.tests.burnin_runner import executar
from agent.config.settings import INTERVALO_METRICAS_SEGUNDOS


def main():
    parser = argparse.ArgumentParser(description="Burn-in Agent")
    parser.add_argument(
        "--api",
        default="http://localhost:8000",
        help="URL base da API central (ex: http://192.168.1.100:8000)",
    )
    parser.add_argument(
        "--intervalo",
        type=int,
        default=INTERVALO_METRICAS_SEGUNDOS,
        help=f"Intervalo em segundos entre coletas de métricas (padrão: {INTERVALO_METRICAS_SEGUNDOS})",
    )
    args = parser.parse_args()

    api = APIClient(base_url=args.api)

    # ------------------------------------------------------------------
    # 1. Coleta de hardware
    # ------------------------------------------------------------------
    print("[Agent] Coletando informações de hardware...")
    hardware = collector.collect()
    print(json.dumps(hardware, indent=2, ensure_ascii=False))

    # ------------------------------------------------------------------
    # 2. Registro na API
    # ------------------------------------------------------------------
    try:
        equipamento_id = api.registrar_equipamento(hardware)
        print(f"[Agent] Equipamento registrado. ID={equipamento_id}")
    except RuntimeError as e:
        print(f"[Agent] ERRO: não foi possível registrar na API: {e}")
        sys.exit(1)

    # ------------------------------------------------------------------
    # 3. Aguarda job pendente
    # ------------------------------------------------------------------
    job = api.aguardar_job(equipamento_id)
    job_id        = job["id"]
    duracao_horas = job["duracao_horas"]

    # ------------------------------------------------------------------
    # 4. Inicia o job na API
    # ------------------------------------------------------------------
    try:
        api.iniciar_job(job_id)
    except RuntimeError as e:
        print(f"[Agent] ERRO ao iniciar job: {e}")
        sys.exit(1)

    # ------------------------------------------------------------------
    # 5+6. Executa os testes com envio de métricas em tempo real
    # ------------------------------------------------------------------
    resultado = executar(
        duracao_horas=duracao_horas,
        on_metrica=lambda m: api.enviar_metrica(job_id, m),
        on_evento=lambda e: api.enviar_evento(job_id, e),
        intervalo_metricas_s=args.intervalo,
    )

    # ------------------------------------------------------------------
    # 7. Finalização
    # ------------------------------------------------------------------
    try:
        api.finalizar_job(job_id, resultado)
    except RuntimeError as e:
        print(f"[Agent] ERRO ao finalizar job: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
