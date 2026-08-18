"""
temperature_test.py
Coleta e avalia temperaturas dos sensores disponíveis no sistema.

O que o SO consegue fornecer:
    - Linux  : lm-sensors / hwmon via psutil.sensors_temperatures()
    - Windows: WMI (psutil não expõe diretamente; marcado como SEM_SUPORTE)
    - macOS  : SMC via psutil.sensors_temperatures() em versões recentes

O sistema diferencia claramente:
    - REAL        : valor lido de um sensor físico
    - INDISPONIVEL: sensor presente mas sem leitura no momento
    - SEM_SUPORTE : o SO não oferece API de temperatura

Critérios de PASS:
    - Todas as temperaturas lidas abaixo de TEMPERATURA_MAX_CRITICA
"""

import platform
import time
from collections.abc import Callable

import psutil

from agent.config.settings import TEMPERATURA_ALERTA, TEMPERATURA_MAX_CRITICA
from agent.tests.base import TestResult, build_fail, build_pass

# Mapeamento de status
STATUS_REAL         = "real"
STATUS_INDISPONIVEL = "indisponivel"
STATUS_SEM_SUPORTE  = "sem_suporte"


def coletar_temperaturas() -> dict[str, dict]:
    """
    Coleta temperaturas dos sensores disponíveis.

    Retorna um dict no formato:
        {
          "coretemp_core_0": { "valor_celsius": 65.0, "status": "real" },
          "acpitz_temp1":    { "valor_celsius": 42.0, "status": "real" },
        }

    Se o SO não suportar:
        { "sistema": { "valor_celsius": None, "status": "sem_suporte" } }
    """
    sistema = platform.system()

    # Windows: psutil não expõe sensores de temperatura
    if sistema == "Windows":
        return {
            "windows_sensors": {
                "valor_celsius": None,
                "status": STATUS_SEM_SUPORTE,
                "mensagem": (
                    "Leitura de temperatura não disponível via psutil no Windows. "
                    "Use HWiNFO64 ou OpenHardwareMonitor para leitura via hardware externo."
                ),
            }
        }

    try:
        sensores = psutil.sensors_temperatures()
    except AttributeError:
        # psutil compilado sem suporte a sensores
        return {
            "sensores": {
                "valor_celsius": None,
                "status": STATUS_SEM_SUPORTE,
                "mensagem": "psutil não tem suporte a sensores nesta plataforma.",
            }
        }

    if not sensores:
        return {
            "sensores": {
                "valor_celsius": None,
                "status": STATUS_INDISPONIVEL,
                "mensagem": "Nenhum sensor de temperatura detectado. Verifique se lm-sensors está instalado.",
            }
        }

    resultado = {}

    for nome_sensor, leituras in sensores.items():
        for leitura in leituras:
            chave = f"{nome_sensor}_{leitura.label or 'geral'}".replace(" ", "_").lower()

            if leitura.current is not None:
                resultado[chave] = {
                    "valor_celsius": round(leitura.current, 1),
                    "status": STATUS_REAL,
                    "limite_alto":   leitura.high,
                    "limite_critico": leitura.critical,
                }
            else:
                resultado[chave] = {
                    "valor_celsius": None,
                    "status": STATUS_INDISPONIVEL,
                }

    return resultado


def run_temperature_test(
    duration: int = 30,
    on_amostra: Callable[[dict], None] | None = None,
) -> TestResult:
    """
    Coleta temperaturas ao longo da duração e avalia se ficaram dentro dos limites.

    Args:
        duration   : duração de monitoramento em segundos
        on_amostra : callback chamado a cada coleta com o snapshot de temperaturas

    Returns:
        TestResult com status PASS ou FAIL
    """
    print(f"[TEMP] Iniciando monitoramento | Duração: {duration}s")

    historico: list[dict] = []
    start_time = time.time()

    while time.time() - start_time < duration:
        snapshot   = coletar_temperaturas()
        elapsed    = int(time.time() - start_time)

        historico.append({"elapsed": elapsed, "sensores": snapshot})

        # Log apenas de sensores com leituras reais
        reais = {k: v for k, v in snapshot.items() if v["status"] == STATUS_REAL}
        if reais:
            resumo = " | ".join(f"{k}: {v['valor_celsius']}°C" for k, v in reais.items())
            print(f"[TEMP] [{elapsed:04d}s] {resumo}")
        else:
            status_info = list(snapshot.values())[0].get("status", "desconhecido")
            print(f"[TEMP] [{elapsed:04d}s] Sem leitura ({status_info})")

        if on_amostra:
            on_amostra({"temperaturas": snapshot, "elapsed": elapsed})

        time.sleep(5)

    # Avalia: procura leituras reais acima do limite crítico
    erros = []
    max_temps: dict[str, float] = {}

    for entrada in historico:
        for sensor, dados in entrada["sensores"].items():
            if dados["status"] == STATUS_REAL and dados["valor_celsius"] is not None:
                valor = dados["valor_celsius"]
                if sensor not in max_temps or valor > max_temps[sensor]:
                    max_temps[sensor] = valor

    for sensor, max_val in max_temps.items():
        if max_val >= TEMPERATURA_MAX_CRITICA:
            erros.append(
                f"Temperatura crítica em '{sensor}': {max_val}°C (limite: {TEMPERATURA_MAX_CRITICA}°C)"
            )

    metricas = {
        "duration_seconds":      duration,
        "max_por_sensor":        max_temps,
        "limite_critico_celsius": TEMPERATURA_MAX_CRITICA,
        "limite_alerta_celsius":  TEMPERATURA_ALERTA,
    }

    # Se não há leituras reais, o teste passa mas registra a indisponibilidade
    if not max_temps:
        primeiro_sensor = list(historico[0]["sensores"].values())[0] if historico else {}
        status_info     = primeiro_sensor.get("status", STATUS_INDISPONIVEL)
        metricas["observacao"] = f"Sem leituras de temperatura disponíveis ({status_info})"
        print(f"[TEMP] PASS (sem leituras disponíveis — {status_info})")
        return build_pass("TEMPERATURA", metricas)

    if erros:
        print(f"[TEMP] FAIL — {erros}")
        return build_fail("TEMPERATURA", erros, metricas)

    max_geral = max(max_temps.values()) if max_temps else 0
    print(f"[TEMP] PASS — temperatura máxima: {max_geral}°C")
    return build_pass("TEMPERATURA", metricas)


if __name__ == "__main__":
    print("Temperatura atual:")
    import json
    print(json.dumps(coletar_temperaturas(), indent=2, ensure_ascii=False))
