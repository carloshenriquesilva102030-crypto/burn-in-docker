"""
base.py
Define o contrato que todos os testes devem seguir.

Todos os testes retornam um TestResult.
O BurnInRunner trata qualquer teste da mesma forma.

Para adicionar um novo teste:
    1. Crie agent/tests/meu_teste.py
    2. Implemente uma função run_meu_teste() -> TestResult
    3. Registre o teste no burnin_runner.py
"""

from dataclasses import dataclass, field


@dataclass
class TestResult:
    """
    Resultado de um teste individual.

    nome    : nome do teste (CPU, RAM, PSU, TEMPERATURA)
    status  : PASS ou FAIL
    erros   : lista de motivos de falha (vazia se PASS)
    metricas: dados coletados durante o teste
    """
    nome: str
    status: str
    erros: list[str] = field(default_factory=list)
    metricas: dict = field(default_factory=dict)

    def passou(self) -> bool:
        return self.status == "PASS"

    def to_dict(self) -> dict:
        return {
            "nome": self.nome,
            "status": self.status,
            "erros": self.erros,
            "metricas": self.metricas,
        }


def build_pass(nome: str, metricas: dict | None = None) -> TestResult:
    return TestResult(nome=nome, status="PASS", erros=[], metricas=metricas or {})


def build_fail(nome: str, erros: list[str], metricas: dict | None = None) -> TestResult:
    return TestResult(nome=nome, status="FAIL", erros=erros, metricas=metricas or {})
