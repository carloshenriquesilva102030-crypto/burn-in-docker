"""
settings.py
Parâmetros de execução dos testes.
Altere aqui para ajustar os critérios de PASS/FAIL e durações.
"""

# ---------------------------------------------------------------------------
# Teste de CPU
# ---------------------------------------------------------------------------

# Percentual mínimo de uso médio esperado durante o teste
CPU_MIN_AVERAGE = 90.0

# Percentual mínimo de uso máximo esperado durante o teste
CPU_MIN_MAX = 95.0

# Duração padrão do teste de CPU em segundos (sobrescrito pela duração do job)
CPU_TEST_DURATION = 60

# ---------------------------------------------------------------------------
# Teste de RAM
# ---------------------------------------------------------------------------

# Percentual máximo de uso de RAM permitido durante o teste
RAM_MAX_USAGE = 90.0

# Duração padrão do teste de RAM em segundos
RAM_TEST_DURATION = 60

# Percentual da RAM total a ser alocado durante o teste
RAM_TEST_USAGE = 50.0

# Limite máximo de alocação em MB (segurança para não travar o sistema)
RAM_TEST_MAX_ALLOCATION_MB = 4096

# ---------------------------------------------------------------------------
# Teste de Temperatura
# ---------------------------------------------------------------------------

# Temperatura máxima permitida em °C (acima disso gera evento TEMPERATURA_ALTA)
TEMPERATURA_MAX_CRITICA = 90.0

# Temperatura de alerta em °C (acima disso gera evento de aviso)
TEMPERATURA_ALERTA = 80.0

# ---------------------------------------------------------------------------
# Monitoramento
# ---------------------------------------------------------------------------

# Intervalo entre coletas de métricas em segundos
INTERVALO_METRICAS_SEGUNDOS = 30

# ---------------------------------------------------------------------------
# Comunicação com a API
# ---------------------------------------------------------------------------

# Timeout de requisições HTTP em segundos
API_TIMEOUT = 10

# Intervalo de polling por job pendente em segundos
POLL_JOB_INTERVALO = 10

# Número de tentativas em caso de falha de comunicação
API_MAX_TENTATIVAS = 3
