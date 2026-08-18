"""
reporter.py
Toda a comunicação do agent com a API central.

Responsabilidades:
    - Registrar o equipamento
    - Fazer polling por jobs pendentes
    - Iniciar e finalizar jobs
    - Enviar métricas e eventos em tempo real

Falhas de rede não param o agent:
    - enviar_metrica e enviar_evento loggam erros mas continuam
    - registrar_equipamento e iniciar_job falham com RuntimeError
      (sem API o agent não pode funcionar)
"""

import time

import requests

from agent.config.settings import API_MAX_TENTATIVAS, API_TIMEOUT, POLL_JOB_INTERVALO
from agent.tests.burnin_runner import BurnInResult


class APIClient:
    def __init__(self, base_url: str, timeout: int = API_TIMEOUT):
        self.base_url = base_url.rstrip("/")
        self.timeout  = timeout
        self.session  = requests.Session()

    def _post(self, path: str, payload: dict) -> dict:
        url = f"{self.base_url}{path}"
        for tentativa in range(API_MAX_TENTATIVAS):
            try:
                resp = self.session.post(url, json=payload, timeout=self.timeout)
                resp.raise_for_status()
                return resp.json()
            except requests.RequestException as e:
                print(f"[API] Erro em POST {path} (tentativa {tentativa + 1}/{API_MAX_TENTATIVAS}): {e}")
                if tentativa < API_MAX_TENTATIVAS - 1:
                    time.sleep(5)
        raise RuntimeError(f"Falha ao chamar {path} após {API_MAX_TENTATIVAS} tentativas.")

    def _get(self, path: str) -> requests.Response:
        url = f"{self.base_url}{path}"
        return self.session.get(url, timeout=self.timeout)

    # ------------------------------------------------------------------
    # Registro do equipamento
    # ------------------------------------------------------------------

    def registrar_equipamento(self, hardware_info: dict) -> int:
        """
        Registra (ou atualiza) o equipamento na API.
        Retorna o equipamento_id.
        """
        resp = self._post("/equipamentos", hardware_info)
        return resp["id"]

    # ------------------------------------------------------------------
    # Job de burn-in
    # ------------------------------------------------------------------

    def aguardar_job(self, equipamento_id: int) -> dict:
        """
        Faz polling na API até receber um job PENDENTE para este equipamento.
        Bloqueia até encontrar um job.
        """
        url_polling = f"/equipamentos/{equipamento_id}/job-pendente"
        print(f"[Agent] Aguardando job para equipamento ID={equipamento_id}...")

        while True:
            try:
                resp = self._get(url_polling)
                if resp.status_code == 200:
                    job = resp.json()
                    print(f"[Agent] Job recebido: ID={job['id']} | Duração: {job['duracao_horas']}h")
                    return job
                # 404 = sem job pendente no momento
            except requests.RequestException as e:
                print(f"[Agent] Erro ao verificar job: {e}")

            time.sleep(POLL_JOB_INTERVALO)

    def iniciar_job(self, job_id: int) -> None:
        self._post(f"/jobs/{job_id}/iniciar", {})
        print(f"[Agent] Job {job_id} iniciado.")

    # ------------------------------------------------------------------
    # Métricas e eventos durante execução
    # ------------------------------------------------------------------

    def enviar_metrica(self, job_id: int, metricas: dict) -> None:
        """Envia snapshot de métricas. Falhas são logadas e não bloqueiam."""
        try:
            self._post(f"/jobs/{job_id}/metricas", metricas)
        except RuntimeError as e:
            print(f"[Reporter] Falha ao enviar métrica: {e}")

    def enviar_evento(self, job_id: int, evento: dict) -> None:
        """Envia evento ao servidor. Falhas são logadas e não bloqueiam."""
        try:
            self._post(f"/jobs/{job_id}/eventos", evento)
        except RuntimeError as e:
            print(f"[Reporter] Falha ao enviar evento: {e}")

    # ------------------------------------------------------------------
    # Finalização
    # ------------------------------------------------------------------

    def finalizar_job(self, job_id: int, resultado: BurnInResult) -> None:
        payload = {
            "aprovado":               resultado.aprovado,
            "duracao_real_segundos":  resultado.duracao_real_segundos,
            "motivo_reprovacao":      resultado.motivo_reprovacao,
            "testes": [t.to_dict() for t in resultado.testes],
        }
        self._post(f"/jobs/{job_id}/finalizar", payload)
        status = "APROVADO ✓" if resultado.aprovado else "REPROVADO ✗"
        print(f"[Agent] Job {job_id} finalizado: {status}")
