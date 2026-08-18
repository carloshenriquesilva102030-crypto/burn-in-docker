"""
cpu_test.py
Teste de carga da CPU.

Estratégia:
    - Inicia um processo por núcleo lógico para saturar todos os cores
    - Coleta CPU% e RAM% a cada segundo durante a duração configurada
    - Avalia se a CPU atingiu os mínimos esperados (CPU_MIN_AVERAGE e CPU_MIN_MAX)
    - Chama on_amostra a cada coleta para envio de métricas em tempo real

Critérios de PASS:
    - Média de CPU >= CPU_MIN_AVERAGE
    - Máximo de CPU >= CPU_MIN_MAX
"""

import multiprocessing
import time
from collections.abc import Callable

import psutil

from agent.config.settings import CPU_MIN_AVERAGE, CPU_MIN_MAX, CPU_TEST_DURATION
from agent.tests.base import TestResult, build_fail, build_pass


def _cpu_worker():
    """Mantém um núcleo da CPU 100% ocupado."""
    while True:
        pass


def run_cpu_test(
    duration: int = CPU_TEST_DURATION,
    on_amostra: Callable[[dict], None] | None = None,
) -> TestResult:
    """
    Executa o teste de carga da CPU.

    Args:
        duration   : duração em segundos
        on_amostra : callback chamado a cada segundo com { cpu_percent, ram_percent, elapsed }
                     usado pelo burnin_runner para enviar métricas em tempo real

    Returns:
        TestResult com status PASS ou FAIL
    """
    cpu_count = multiprocessing.cpu_count()
    cpu_samples: list[float] = []
    ram_samples: list[float] = []

    print(f"[CPU] Iniciando teste | CPUs: {cpu_count} | Duração: {duration}s")

    workers = []
    for _ in range(cpu_count):
        p = multiprocessing.Process(target=_cpu_worker)
        p.start()
        workers.append(p)

    start_time = time.time()

    try:
        while time.time() - start_time < duration:
            cpu_usage = psutil.cpu_percent(interval=1)
            memory    = psutil.virtual_memory()

            cpu_samples.append(cpu_usage)
            ram_samples.append(memory.percent)

            elapsed = int(time.time() - start_time)

            print(f"[CPU] [{elapsed:04d}s] CPU: {cpu_usage:5.1f}% | RAM: {memory.percent:5.1f}%")

            if on_amostra:
                on_amostra({
                    "cpu_percent":  cpu_usage,
                    "ram_percent":  memory.percent,
                    "ram_usado_gb": round(memory.used / (1024 ** 3), 2),
                    "elapsed":      elapsed,
                })

    finally:
        print("[CPU] Encerrando workers...")
        for p in workers:
            p.terminate()
            p.join()

    if not cpu_samples:
        return build_fail("CPU", ["Nenhuma amostra coletada durante o teste."])

    cpu_average = round(sum(cpu_samples) / len(cpu_samples), 2)
    cpu_max     = round(max(cpu_samples), 2)
    ram_initial = round(ram_samples[0], 2)
    ram_final   = round(ram_samples[-1], 2)

    metricas = {
        "duration_seconds": duration,
        "cpu_average":      cpu_average,
        "cpu_max":          cpu_max,
        "ram_initial":      ram_initial,
        "ram_final":        ram_final,
    }

    erros = []

    if cpu_average < CPU_MIN_AVERAGE:
        erros.append(f"CPU média abaixo do esperado: {cpu_average:.2f}% (mínimo: {CPU_MIN_AVERAGE}%)")

    if cpu_max < CPU_MIN_MAX:
        erros.append(f"CPU máxima abaixo do esperado: {cpu_max:.2f}% (mínimo: {CPU_MIN_MAX}%)")

    if erros:
        print(f"[CPU] FAIL — {erros}")
        return build_fail("CPU", erros, metricas)

    print(f"[CPU] PASS — média: {cpu_average}% | máx: {cpu_max}%")
    return build_pass("CPU", metricas)


if __name__ == "__main__":
    resultado = run_cpu_test(duration=10)
    print(resultado)
