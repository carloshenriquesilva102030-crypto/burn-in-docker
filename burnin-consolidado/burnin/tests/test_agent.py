"""
test_agent.py
Testes automatizados do agente: collector, testes de hardware e runner.

Executar:
    pytest tests/test_agent.py -v
"""

import sys
import os

# Garante que o projeto raiz está no path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from agent.tests.base import TestResult, build_pass, build_fail
from agent.tests.cpu_test import run_cpu_test
from agent.tests.ram_test import run_ram_test
from agent.tests.temperature_test import coletar_temperaturas
from agent.tests.psu_test import coletar_tensoes, avaliar_tensao
from agent.collector import collect, get_mac_address, get_cpu_info, get_ram_info, get_disk_info


# ---------------------------------------------------------------------------
# TestResult (contrato base)
# ---------------------------------------------------------------------------

class TestContrato:
    def test_build_pass_retorna_status_pass(self):
        r = build_pass("CPU", {"cpu_average": 95.0})
        assert r.status == "PASS"
        assert r.passou() is True
        assert r.erros == []

    def test_build_fail_retorna_status_fail(self):
        r = build_fail("CPU", ["CPU média abaixo do esperado: 50%"])
        assert r.status == "FAIL"
        assert r.passou() is False
        assert len(r.erros) == 1

    def test_to_dict_contém_campos_obrigatórios(self):
        r = build_pass("RAM", {"ram_max": 60.5})
        d = r.to_dict()
        assert "nome" in d
        assert "status" in d
        assert "erros" in d
        assert "metricas" in d

    def test_testresult_dataclass(self):
        r = TestResult(nome="CPU", status="PASS")
        assert r.nome == "CPU"
        assert r.erros == []
        assert r.metricas == {}


# ---------------------------------------------------------------------------
# Collector
# ---------------------------------------------------------------------------

class TestCollector:
    def test_collect_retorna_campos_obrigatórios(self):
        dados = collect()
        assert "mac_address" in dados
        assert "hostname" in dados
        assert "sistema_operacional" in dados
        assert "cpu" in dados
        assert "ram" in dados
        assert "discos" in dados

    def test_mac_address_nao_vazio(self):
        mac = get_mac_address()
        assert mac
        assert mac != ""
        assert len(mac) > 0

    def test_cpu_info_tem_campos_esperados(self):
        cpu = get_cpu_info()
        assert "modelo" in cpu
        assert "nucleos_logicos" in cpu
        assert isinstance(cpu["nucleos_logicos"], int)
        assert cpu["nucleos_logicos"] >= 1

    def test_ram_info_maior_que_zero(self):
        ram = get_ram_info()
        assert "total_gb" in ram
        assert ram["total_gb"] > 0

    def test_disk_info_é_lista(self):
        discos = get_disk_info()
        assert isinstance(discos, list)


# ---------------------------------------------------------------------------
# Teste de CPU (duração curta para CI)
# ---------------------------------------------------------------------------

class TestCPU:
    def test_cpu_retorna_testresult(self):
        resultado = run_cpu_test(duration=3)
        assert isinstance(resultado, TestResult)
        assert resultado.nome == "CPU"
        assert resultado.status in ("PASS", "FAIL")

    def test_cpu_metricas_preenchidas(self):
        resultado = run_cpu_test(duration=3)
        assert "cpu_average" in resultado.metricas
        assert "cpu_max" in resultado.metricas
        assert resultado.metricas["cpu_average"] >= 0

    def test_cpu_callback_chamado(self):
        amostras = []
        run_cpu_test(duration=3, on_amostra=lambda d: amostras.append(d))
        assert len(amostras) > 0
        assert "cpu_percent" in amostras[0]


# ---------------------------------------------------------------------------
# Teste de RAM
# ---------------------------------------------------------------------------

class TestRAM:
    def test_ram_retorna_testresult(self):
        resultado = run_ram_test(duration=3)
        assert isinstance(resultado, TestResult)
        assert resultado.nome == "RAM"
        assert resultado.status in ("PASS", "FAIL")

    def test_ram_metricas_preenchidas(self):
        resultado = run_ram_test(duration=3)
        assert "ram_max" in resultado.metricas
        assert resultado.metricas["ram_max"] > 0

    def test_ram_callback_chamado(self):
        amostras = []
        run_ram_test(duration=3, on_amostra=lambda d: amostras.append(d))
        assert len(amostras) > 0


# ---------------------------------------------------------------------------
# Teste de Temperatura
# ---------------------------------------------------------------------------

class TestTemperatura:
    def test_coletar_temperaturas_retorna_dict(self):
        temps = coletar_temperaturas()
        assert isinstance(temps, dict)
        assert len(temps) > 0

    def test_cada_sensor_tem_status(self):
        temps = coletar_temperaturas()
        for sensor, dados in temps.items():
            assert "status" in dados
            assert dados["status"] in ("real", "indisponivel", "sem_suporte")

    def test_sensor_real_tem_valor(self):
        temps = coletar_temperaturas()
        for sensor, dados in temps.items():
            if dados["status"] == "real":
                assert dados["valor_celsius"] is not None
                assert isinstance(dados["valor_celsius"], (int, float))


# ---------------------------------------------------------------------------
# Teste de PSU
# ---------------------------------------------------------------------------

class TestPSU:
    def test_coletar_tensoes_retorna_dict(self):
        tensoes = coletar_tensoes()
        assert isinstance(tensoes, dict)
        assert len(tensoes) > 0

    def test_cada_tensao_tem_status(self):
        tensoes = coletar_tensoes()
        for sensor, dados in tensoes.items():
            assert "status" in dados
            assert dados["status"] in ("real", "indisponivel", "sem_suporte")

    def test_avaliar_tensao_12v_ok(self):
        ok, msg = avaliar_tensao("12v_rail", 12.0)
        assert ok is True
        assert msg is None

    def test_avaliar_tensao_12v_fora_limite(self):
        ok, msg = avaliar_tensao("12v_rail", 10.5)  # abaixo de 10.8V
        assert ok is False
        assert msg is not None

    def test_avaliar_tensao_5v_ok(self):
        ok, msg = avaliar_tensao("5v_rail", 5.0)
        assert ok is True

    def test_avaliar_tensao_nao_identificada_passa(self):
        # Tensão que não bate com nenhum rail ATX não deve reprovar
        ok, msg = avaliar_tensao("unknown_sensor", 1.8)
        assert ok is True
