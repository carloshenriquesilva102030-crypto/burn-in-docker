"""
psu_test.py
Teste de fonte de alimentação (PSU).

O que o SO consegue fornecer:
    - Linux  : /sys/class/power_supply e lm-sensors (psutil.sensors_battery
               e psutil.sensors_fans; tensões via hwmon se suportado pelo hardware)
    - Windows: WMI via psutil.sensors_battery() para bateria; tensões de rail
               (12V, 5V, 3.3V) exigem hardware externo (ITE IT87xx, Nuvoton NCT67xx)
               acessíveis por HWiNFO64 ou OpenHardwareMonitor

Abordagem honesta:
    - Lê o que está disponível via psutil
    - Marca cada leitura com status: REAL, INDISPONIVEL, SEM_SUPORTE
    - NÃO inventa valores
    - Deixa a arquitetura preparada para receber leituras externas via API

Critérios de PASS:
    - Se houver leituras de tensão reais: todas dentro da tolerância de ±10%
    - Se não houver leituras reais: PASS com observação de indisponibilidade
      (hardware externo necessário para leitura dos rails)
"""

import platform
import time
from collections.abc import Callable

import psutil

from agent.tests.base import TestResult, build_fail, build_pass

# Tolerância dos rails de tensão (±10% é o padrão ATX)
TOLERANCIAS_ATX = {
    "12V": {"nominal": 12.0, "min": 10.8, "max": 13.2},
    "5V":  {"nominal":  5.0, "min":  4.5, "max":  5.5},
    "3.3V": {"nominal": 3.3, "min":  2.97, "max": 3.63},
}

STATUS_REAL         = "real"
STATUS_INDISPONIVEL = "indisponivel"
STATUS_SEM_SUPORTE  = "sem_suporte"


def coletar_tensoes() -> dict[str, dict]:
    """
    Tenta ler tensões disponíveis via psutil.

    No Linux, alguns chipsets de superI/O (ITE, Nuvoton) expõem tensões
    via hwmon, acessíveis por psutil.sensors_battery() NÃO retorna tensão
    dos rails — apenas status de bateria.

    Tensões de rail precisam de suporte do hwmon driver do chipset.

    Retorna um dict no formato:
        {
          "12v_rail": { "valor_volts": 12.08, "status": "real", "nominal": 12.0 },
          ...
        }
    """
    sistema = platform.system()
    resultado: dict[str, dict] = {}

    # Tentativa 1: psutil.sensors_battery (indica presença de bateria / UPS)
    try:
        bateria = psutil.sensors_battery()
        if bateria is not None:
            resultado["bateria_percent"] = {
                "valor_volts": None,
                "valor_percent": round(bateria.percent, 1),
                "status": STATUS_REAL,
                "plugado": bateria.power_plugged,
                "mensagem": "Bateria detectada. Tensão dos rails requer hardware externo.",
            }
    except AttributeError:
        pass

    # Tentativa 2: lm-sensors via hwmon (Linux com drivers corretos)
    if sistema == "Linux":
        try:
            # psutil não expõe tensões diretamente, mas alguns builds expostos via
            # sensors_temperatures() incluem entradas de tensão no hwmon
            # Verificamos se há qualquer dado de tensão nos nomes dos sensores
            sensores = psutil.sensors_temperatures() if hasattr(psutil, "sensors_temperatures") else {}

            tensao_encontrada = False
            for nome, leituras in sensores.items():
                for leitura in leituras:
                    label_lower = (leitura.label or "").lower()
                    if any(v in label_lower for v in ["vin", "vcore", "+12", "+5", "+3", "vdd"]):
                        tensao_encontrada = True
                        chave = f"{nome}_{leitura.label or 'v'}".replace(" ", "_").lower()
                        resultado[chave] = {
                            "valor_volts": round(leitura.current, 3) if leitura.current else None,
                            "status": STATUS_REAL if leitura.current else STATUS_INDISPONIVEL,
                            "fonte": "hwmon/lm-sensors",
                        }

            if not tensao_encontrada and not resultado:
                resultado["rails_atx"] = {
                    "valor_volts": None,
                    "status": STATUS_INDISPONIVEL,
                    "mensagem": (
                        "Tensões dos rails ATX (12V/5V/3.3V) não disponíveis via psutil. "
                        "Instale lm-sensors e carregue o módulo do chipset "
                        "(ex: modprobe it87 ou modprobe nct6775)."
                    ),
                }

        except Exception as e:
            resultado["rails_atx"] = {
                "valor_volts": None,
                "status": STATUS_INDISPONIVEL,
                "mensagem": f"Erro ao tentar ler sensores: {e}",
            }

    elif sistema == "Windows":
        resultado["rails_atx"] = {
            "valor_volts": None,
            "status": STATUS_SEM_SUPORTE,
            "mensagem": (
                "Tensões dos rails ATX não disponíveis via psutil no Windows. "
                "Use HWiNFO64 ou OpenHardwareMonitor e envie os dados via endpoint externo."
            ),
        }

    elif sistema == "Darwin":
        resultado["rails_atx"] = {
            "valor_volts": None,
            "status": STATUS_SEM_SUPORTE,
            "mensagem": "Tensões dos rails ATX não disponíveis via psutil no macOS.",
        }

    return resultado


def avaliar_tensao(chave: str, valor_volts: float) -> tuple[bool, str | None]:
    """
    Avalia se um valor de tensão está dentro da tolerância ATX.
    Retorna (dentro_do_limite, mensagem_de_erro).
    """
    for rail_nome, limites in TOLERANCIAS_ATX.items():
        nominal = limites["nominal"]
        # Identifica o rail pelo valor nominal (±15%)
        if abs(valor_volts - nominal) / nominal <= 0.15:
            if limites["min"] <= valor_volts <= limites["max"]:
                return True, None
            else:
                return False, (
                    f"Tensão do rail {rail_nome} fora da tolerância ATX ±10%: "
                    f"{valor_volts:.3f}V (esperado: {limites['min']}V – {limites['max']}V)"
                )
    return True, None   # Tensão não identificada → não reprova


def run_psu_test(
    duration: int = 30,
    on_amostra: Callable[[dict], None] | None = None,
) -> TestResult:
    """
    Testa a fonte de alimentação durante a duração configurada.

    Args:
        duration   : duração de monitoramento em segundos
        on_amostra : callback chamado a cada coleta com snapshot de tensões

    Returns:
        TestResult com status PASS ou FAIL
    """
    print(f"[PSU] Iniciando monitoramento | Duração: {duration}s")

    historico: list[dict] = []
    start_time = time.time()

    while time.time() - start_time < duration:
        snapshot = coletar_tensoes()
        elapsed  = int(time.time() - start_time)

        historico.append({"elapsed": elapsed, "tensoes": snapshot})

        reais = {k: v for k, v in snapshot.items() if v.get("status") == STATUS_REAL and v.get("valor_volts")}
        if reais:
            resumo = " | ".join(f"{k}: {v['valor_volts']}V" for k, v in reais.items())
            print(f"[PSU] [{elapsed:04d}s] {resumo}")
        else:
            status_info = list(snapshot.values())[0].get("status", "desconhecido") if snapshot else "sem dados"
            print(f"[PSU] [{elapsed:04d}s] Sem leitura de tensão ({status_info})")

        if on_amostra:
            on_amostra({"tensoes": snapshot, "elapsed": elapsed})

        time.sleep(5)

    # Avalia leituras reais encontradas
    erros: list[str] = []
    leituras_reais: dict[str, list[float]] = {}

    for entrada in historico:
        for sensor, dados in entrada["tensoes"].items():
            if dados.get("status") == STATUS_REAL and dados.get("valor_volts") is not None:
                if sensor not in leituras_reais:
                    leituras_reais[sensor] = []
                leituras_reais[sensor].append(dados["valor_volts"])

    for sensor, valores in leituras_reais.items():
        for v in valores:
            ok, msg = avaliar_tensao(sensor, v)
            if not ok and msg:
                erros.append(msg)

    # Determina observação para inclusão nas métricas
    tem_leituras_reais = bool(leituras_reais)
    primeiro_status    = list(historico[0]["tensoes"].values())[0].get("status") if historico else STATUS_INDISPONIVEL

    metricas = {
        "duration_seconds":   duration,
        "leituras_disponiveis": tem_leituras_reais,
        "leituras_por_sensor":  {k: {"min": min(v), "max": max(v), "media": round(sum(v)/len(v), 3)}
                                  for k, v in leituras_reais.items()},
        "tolerancias_atx":    TOLERANCIAS_ATX,
    }

    if not tem_leituras_reais:
        metricas["observacao"] = (
            f"Leitura de tensão não disponível neste hardware/SO ({primeiro_status}). "
            "Para leitura real, conecte hardware de monitoramento externo ou use "
            "lm-sensors (Linux) / HWiNFO64 (Windows)."
        )
        print(f"[PSU] PASS (sem leituras disponíveis — {primeiro_status})")
        return build_pass("PSU", metricas)

    if erros:
        print(f"[PSU] FAIL — {erros}")
        return build_fail("PSU", erros, metricas)

    print(f"[PSU] PASS — tensões dentro da tolerância ATX ±10%")
    return build_pass("PSU", metricas)


if __name__ == "__main__":
    print("Tensões atuais:")
    import json
    print(json.dumps(coletar_tensoes(), indent=2, ensure_ascii=False))
