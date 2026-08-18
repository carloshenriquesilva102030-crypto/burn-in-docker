"""
ram_test.py
Teste de carga da memória RAM.

Estratégia:
    - Aloca um bloco de memória real (escrita em cada página para forçar uso físico)
    - Monitora o uso de RAM durante a duração configurada
    - Avalia se o uso máximo ficou dentro do limite permitido
    - Chama on_amostra a cada segundo para envio de métricas em tempo real

Critérios de PASS:
    - Uso máximo de RAM <= RAM_MAX_USAGE
"""

import time
from collections.abc import Callable

import psutil

from agent.config.settings import (
    RAM_MAX_USAGE,
    RAM_TEST_DURATION,
    RAM_TEST_MAX_ALLOCATION_MB,
    RAM_TEST_USAGE,
)
from agent.tests.base import TestResult, build_fail, build_pass


def _calcular_bytes_para_alocar() -> int:
    """
    Calcula quantos bytes alocar com base em RAM_TEST_USAGE (% da RAM total).
    Respeita o limite RAM_TEST_MAX_ALLOCATION_MB e a memória disponível.
    """
    memory      = psutil.virtual_memory()
    alvo        = int(memory.total * (RAM_TEST_USAGE / 100))
    limite_mb   = RAM_TEST_MAX_ALLOCATION_MB * 1024 * 1024
    return min(alvo, memory.available, limite_mb)


def _alocar_memoria(size_bytes: int) -> list[bytearray]:
    """
    Aloca memória em blocos de 1 MB e escreve em cada página
    para garantir uso físico real (sem lazy allocation).
    """
    bloco_size = 1024 * 1024   # 1 MB
    blocos     = []
    alocado    = 0

    while alocado < size_bytes:
        tamanho = min(bloco_size, size_bytes - alocado)
        bloco   = bytearray(tamanho)

        # Escreve a cada 4096 bytes (tamanho de página) para forçar alocação física
        for i in range(0, tamanho, 4096):
            bloco[i] = 1

        blocos.append(bloco)
        alocado += tamanho

    return blocos


def run_ram_test(
    duration: int = RAM_TEST_DURATION,
    on_amostra: Callable[[dict], None] | None = None,
) -> TestResult:
    """
    Executa o teste de carga da memória RAM.

    Args:
        duration   : duração em segundos
        on_amostra : callback chamado a cada segundo com { ram_percent, ram_usado_gb, elapsed }

    Returns:
        TestResult com status PASS ou FAIL
    """
    bytes_para_alocar = _calcular_bytes_para_alocar()
    mb_para_alocar    = bytes_para_alocar / (1024 ** 2)

    print(f"[RAM] Iniciando teste | Alocação: {mb_para_alocar:.0f} MB | Duração: {duration}s")

    memoria_alocada = _alocar_memoria(bytes_para_alocar)

    samples: list[float] = []
    start_time = time.time()

    try:
        while time.time() - start_time < duration:
            memory = psutil.virtual_memory()
            samples.append(memory.percent)

            elapsed = int(time.time() - start_time)

            print(f"[RAM] [{elapsed:04d}s] RAM: {memory.percent:5.1f}% ({memory.used / (1024**3):.2f} GB usado)")

            if on_amostra:
                on_amostra({
                    "ram_percent":  memory.percent,
                    "ram_usado_gb": round(memory.used / (1024 ** 3), 2),
                    "elapsed":      elapsed,
                })

            time.sleep(1)

    finally:
        # Libera explicitamente para não interferir em testes subsequentes
        del memoria_alocada

    if not samples:
        return build_fail("RAM", ["Nenhuma amostra coletada durante o teste."])

    ram_max     = round(max(samples), 2)
    ram_average = round(sum(samples) / len(samples), 2)

    metricas = {
        "duration_seconds":    duration,
        "alocado_mb":          round(mb_para_alocar, 1),
        "ram_max":             ram_max,
        "ram_average":         ram_average,
    }

    erros = []

    if ram_max > RAM_MAX_USAGE:
        erros.append(f"Uso máximo de RAM acima do limite: {ram_max:.2f}% (limite: {RAM_MAX_USAGE}%)")

    if erros:
        print(f"[RAM] FAIL — {erros}")
        return build_fail("RAM", erros, metricas)

    print(f"[RAM] PASS — máximo: {ram_max}% | média: {ram_average}%")
    return build_pass("RAM", metricas)


if __name__ == "__main__":
    resultado = run_ram_test(duration=10)
    print(resultado)
