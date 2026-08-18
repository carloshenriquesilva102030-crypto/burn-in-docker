# Sistema de Burn-in

Sistema de teste e validação de hardware para múltiplas máquinas.

Um agente roda em cada equipamento, executa os testes, e envia os resultados para um servidor central. Um painel web permite acompanhar tudo em tempo real.

---

## Arquitetura

```
Equipamento (Agent)
    │
    │  HTTP (polling + envio de métricas)
    ▼
Backend (FastAPI)
    │
    │  SQLAlchemy
    ▼
PostgreSQL
    ▲
    │  HTTP (polling)
Frontend (Streamlit)
```

### Componentes

**backend/** — API central (FastAPI + PostgreSQL)

- Recebe registro de equipamentos
- Gerencia jobs de burn-in (PENDENTE → EM_EXECUCAO → APROVADO/REPROVADO)
- Armazena métricas e eventos em tempo real
- Expõe endpoints de status para o frontend

**agent/** — Agente que roda em cada máquina sob teste

- Coleta informações de hardware (MAC, CPU, RAM, discos, GPU)
- Faz polling por jobs pendentes
- Executa os testes: CPU, RAM, Temperatura, PSU
- Envia métricas a cada N segundos durante os testes

**frontend/** — Dois painéis Streamlit

- Painel 1: gerenciamento de equipamentos e histórico de jobs
- Painel 2: acompanhamento em tempo real de um burn-in em execução

---

## Instalação

### Requisitos

- Python 3.11+
- PostgreSQL 14+ (para o backend em produção)
- Linux, Windows ou macOS

### Dependências

```bash
pip install -r requirements.txt
pip install -r requirements-dev.txt   # apenas para rodar os testes
```

### Banco de dados

```bash
# Criar banco e usuário no PostgreSQL
createdb burnin
psql -c "CREATE USER burnin WITH PASSWORD 'burnin';"
psql -c "GRANT ALL PRIVILEGES ON DATABASE burnin TO burnin;"
```

Ou configure via variável de ambiente:

```bash
export DATABASE_URL="postgresql://usuario:senha@host:5432/burnin"
```

---

## Execução

### 1. Backend

```bash
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

O backend cria as tabelas automaticamente no startup.

Documentação interativa disponível em: `http://localhost:8000/docs`

### 2. Agent (em cada máquina a ser testada)

```bash
# Aponta para o servidor onde o backend está rodando
python -m agent.main --api http://IP_DO_SERVIDOR:8000

# Intervalo de coleta de métricas menor (padrão: 30s)
python -m agent.main --api http://IP_DO_SERVIDOR:8000 --intervalo 10
```

O agent vai:
1. Coletar informações de hardware da máquina
2. Registrar o equipamento na API
3. Aguardar um job ser criado (polling a cada 10s)
4. Executar os testes quando um job for atribuído
5. Enviar métricas em tempo real durante os testes
6. Finalizar o job com APROVADO ou REPROVADO

### 3. Frontend

```bash
streamlit run frontend/app.py
```

Acesse em: `http://localhost:8501`

Para apontar para uma API diferente:

```bash
BURNIN_API_URL=http://IP_DO_SERVIDOR:8000 streamlit run frontend/app.py
```

---

## Configuração

### Parâmetros dos testes (agent/config/settings.py)

```python
# Teste de CPU
CPU_MIN_AVERAGE = 90.0        # % mínimo de uso médio para PASS
CPU_MIN_MAX = 95.0            # % mínimo de uso máximo para PASS
CPU_TEST_DURATION = 60        # duração padrão em segundos

# Teste de RAM
RAM_MAX_USAGE = 90.0          # % máximo permitido para PASS
RAM_TEST_DURATION = 60        # duração padrão em segundos
RAM_TEST_USAGE = 50.0         # % da RAM total a alocar
RAM_TEST_MAX_ALLOCATION_MB = 4096  # limite de alocação

# Temperatura
TEMPERATURA_MAX_CRITICA = 90.0   # °C — acima disso gera FAIL
TEMPERATURA_ALERTA = 80.0        # °C — acima disso gera evento de aviso

# Comunicação
INTERVALO_METRICAS_SEGUNDOS = 30  # frequência de envio de snapshots
```

---

## Fluxo de uma execução completa

```
Operador cria job no painel (equipamento_id, duracao_horas)
    │
    │  POST /jobs
    ▼
Job criado com status PENDENTE
    │
    │  Agent faz polling GET /equipamentos/{id}/job-pendente
    ▼
Agent recebe o job
    │
    │  POST /jobs/{id}/iniciar
    ▼
Job: PENDENTE → EM_EXECUCAO
    │
    │  Agent executa os testes sequencialmente:
    │    1. CPU  (duração configurada)
    │    2. RAM  (duração configurada)
    │    3. Temperatura (até 5 min de amostragem)
    │    4. PSU  (até 5 min de amostragem)
    │
    │  A cada amostra: POST /jobs/{id}/metricas
    │  A cada evento:  POST /jobs/{id}/eventos
    │
    │  Frontend consulta: GET /jobs/{id}/status (a cada 5s)
    ▼
Testes concluídos
    │
    │  POST /jobs/{id}/finalizar { aprovado, testes, duracao_real }
    ▼
Job: EM_EXECUCAO → APROVADO / REPROVADO
```

---

## Testes de hardware

### CPU

Satura todos os núcleos lógicos com processos em loop infinito. Coleta CPU% e RAM% a cada segundo. Avalia se a média e o máximo atingiram os mínimos configurados.

### RAM

Aloca um bloco de memória real (com escrita em cada página para forçar uso físico). Monitora o uso durante a duração configurada. Avalia se o pico ficou abaixo do limite.

### Temperatura

Coleta sensores via `psutil.sensors_temperatures()`. Diferencia claramente:
- `real`: valor lido de sensor físico
- `indisponivel`: sensor presente mas sem leitura (ex: lm-sensors não instalado no Linux)
- `sem_suporte`: SO não expõe sensores via psutil (Windows)

No Linux, instale `lm-sensors` e execute `sensors-detect` para habilitar leitura.

### PSU (fonte)

Tenta ler tensões via hwmon (Linux) ou bateria via psutil. Avalia tensões reais contra a tolerância ATX ±10% (12V: 10.8–13.2V, 5V: 4.5–5.5V, 3.3V: 2.97–3.63V).

Leituras de tensão dos rails ATX em desktops requerem chip de superI/O compatível (ITE IT87xx, Nuvoton NCT67xx) com driver carregado. No Windows, use HWiNFO64 ou OpenHardwareMonitor para obter esses valores externamente.

---

## Banco de dados

### Tabelas

**equipamentos** — máquinas registradas pelo agent (identificadas por MAC)

**jobs** — execuções de burn-in com ciclo de vida completo

**resultados_testes** — resultado individual de cada teste dentro de um job

**metricas** — snapshots de CPU, RAM, temperatura e tensão durante o job

**eventos** — ocorrências durante o job (temperatura alta, falha de teste, etc.)

---

## API

Documentação completa em: `http://localhost:8000/docs`

Endpoints principais:

```
POST /equipamentos              Registrar equipamento (agent)
GET  /equipamentos              Listar todos os equipamentos
GET  /equipamentos/{id}/job-pendente   Polling do agent por jobs

POST /jobs                      Criar job de burn-in (operador)
GET  /jobs                      Listar todos os jobs
GET  /jobs/{id}/status          Status em tempo real (frontend)
POST /jobs/{id}/iniciar         Iniciar execução (agent)
POST /jobs/{id}/finalizar       Finalizar com resultado (agent)

POST /jobs/{id}/metricas        Enviar snapshot de métricas (agent)
GET  /jobs/{id}/metricas        Listar métricas do job
POST /jobs/{id}/eventos         Registrar evento (agent)
GET  /jobs/{id}/eventos         Listar eventos do job
```

---

## Testes automatizados

```bash
# Todos os testes (agent + API)
pytest tests/ -v

# Apenas testes do agent (sem banco, sem rede)
pytest tests/test_agent.py -v

# Apenas testes da API
pytest tests/test_api.py -v
```

Os testes da API usam SQLite em arquivo temporário (não precisa de PostgreSQL).

---

## Como adicionar um novo teste

1. Crie `agent/tests/meu_teste.py`
2. Implemente `run_meu_teste(duration, on_amostra) -> TestResult`
3. Use `build_pass()` ou `build_fail()` de `agent/tests/base.py`
4. Registre no `burnin_runner.py`:
   - Importe a função
   - Execute com callback de métricas
   - Adicione o resultado à lista `resultados`
5. Crie testes em `tests/test_agent.py`

O resto do sistema (API, banco, frontend) funciona automaticamente — o runner serializa qualquer `TestResult` e envia para a API.

---

## Integração com Grafana

Veja a seção abaixo para o plano completo de integração.

### Arquitetura recomendada

```
Burn-in Agent
    │ POST métricas a cada 30s
    ▼
Backend (FastAPI)
    │ salva em PostgreSQL
    ▼
PostgreSQL
    │ datasource nativo
    ▼
Grafana
```

PostgreSQL é suficiente para este volume. Não é necessário Prometheus ou InfluxDB para começar — o Grafana lê PostgreSQL diretamente via plugin nativo.

### Métricas disponíveis para dashboards

Da tabela `metricas`:
- `cpu_percent` — uso de CPU por snapshot
- `ram_percent` — uso de RAM por snapshot
- `ram_usado_gb` — GB de RAM usados
- `temperaturas` (JSON) — valor por sensor
- `tensoes` (JSON) — valor por rail de tensão

Da tabela `jobs`:
- `status` — PENDENTE / EM_EXECUCAO / APROVADO / REPROVADO
- `duracao_real_segundos` — duração total real
- `aprovado` — booleano de resultado

Da tabela `eventos`:
- `tipo` / `descricao` / `critico` — alertas e falhas

### Queries de exemplo para Grafana

**CPU ao longo do tempo de um job:**
```sql
SELECT
  to_timestamp(timestamp) AS time,
  cpu_percent AS "CPU %"
FROM metricas
WHERE job_id = $job_id
ORDER BY timestamp
```

**Temperatura máxima por job:**
```sql
SELECT
  j.id AS job_id,
  MAX((m.temperaturas->>'coretemp_core_0')::float) AS max_temp
FROM metricas m
JOIN jobs j ON j.id = m.job_id
GROUP BY j.id
```

**Taxa de aprovação por equipamento:**
```sql
SELECT
  e.hostname,
  COUNT(*) FILTER (WHERE j.aprovado = true) AS aprovados,
  COUNT(*) FILTER (WHERE j.aprovado = false) AS reprovados
FROM jobs j
JOIN equipamentos e ON e.id = j.equipamento_id
GROUP BY e.hostname
```

### Alertas recomendados

Configure alertas no Grafana para:

- Temperatura CPU ≥ 90°C durante um job
- RAM % > 95% (pode indicar falha de alocação)
- Job com status EM_EXECUCAO há mais de `duracao_horas + 1h` (travado)
- Equipamento sem contato (ultimo_contato) há mais de 5 minutos
- Taxa de reprovação > 20% nas últimas 24h

### Dashboards sugeridos

1. **Visão geral** — tabela de equipamentos, jobs ativos, aprovações da semana
2. **Job em execução** — CPU/RAM/temperatura em linha do tempo, alertas
3. **Temperatura** — mapa de calor por sensor e por equipamento
4. **Histórico** — tendência de aprovação, duração média, componentes mais problemáticos
5. **PSU/Tensão** — gráfico de tensão por rail ao longo do tempo (quando disponível)
