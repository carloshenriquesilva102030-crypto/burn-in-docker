"""
collector.py
Coleta as informações de hardware da máquina.

Cross-platform: Linux, Windows, macOS.

Informações coletadas:
    - mac_address         : endereço MAC do primeiro adaptador físico ativo
    - serial              : número de série do sistema (dmidecode no Linux)
    - hostname            : nome da máquina
    - sistema_operacional : sistema e versão
    - cpu                 : modelo, núcleos físicos/lógicos, frequência
    - ram                 : total em GB
    - discos              : lista de partições físicas
    - gpus                : lista de GPUs (se nvidia-smi disponível)

Execute isolado para verificar detecção:
    python -m agent.collector
"""

import platform
import subprocess
import uuid

import psutil


def get_mac_address() -> str:
    """
    Retorna o MAC do primeiro adaptador de rede físico ativo.

    Ignora loopback, interfaces virtuais (docker, veth, virbr, vmnet).
    Fallback: UUID determinístico baseado no hostname.
    """
    stats = psutil.net_if_stats()

    for name, addrs in psutil.net_if_addrs().items():
        # Ignora interfaces que não estão UP
        if name in stats and not stats[name].isup:
            continue

        # Ignora interfaces virtuais
        if any(skip in name.lower() for skip in ["lo", "docker", "veth", "virbr", "vmnet", "loopback"]):
            continue

        for addr in addrs:
            if addr.family == psutil.AF_LINK:
                mac = addr.address
                if mac and mac not in ("00:00:00:00:00:00", ""):
                    return mac.upper()

    # Fallback determinístico (sempre gera o mesmo MAC para o mesmo hostname)
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, platform.node())).upper()


def get_serial_number() -> str | None:
    """
    Tenta obter o número de série via dmidecode (requer root no Linux).
    Retorna None se não disponível ou sem permissão.
    """
    try:
        result = subprocess.run(
            ["dmidecode", "-s", "system-serial-number"],
            capture_output=True, text=True, timeout=5,
        )
        serial = result.stdout.strip()
        if serial and serial.lower() not in ("", "not specified", "to be filled by o.e.m.", "default string"):
            return serial
    except (FileNotFoundError, subprocess.TimeoutExpired, PermissionError):
        pass
    return None


def get_cpu_info() -> dict:
    """Retorna informações detalhadas da CPU."""
    freq = psutil.cpu_freq()

    # Tenta nome mais descritivo no Windows via registro
    modelo = platform.processor() or "Desconhecido"
    if platform.system() == "Windows":
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            )
            modelo, _ = winreg.QueryValueEx(key, "ProcessorNameString")
            winreg.CloseKey(key)
            modelo = modelo.strip()
        except Exception:
            pass

    return {
        "modelo":           modelo,
        "nucleos_fisicos":  psutil.cpu_count(logical=False),
        "nucleos_logicos":  psutil.cpu_count(logical=True),
        "frequencia_mhz":   round(freq.max, 0) if freq else None,
    }


def get_ram_info() -> dict:
    """Retorna capacidade total de RAM."""
    ram = psutil.virtual_memory()
    return {
        "total_gb": round(ram.total / (1024 ** 3), 2),
    }


def get_disk_info() -> list[dict]:
    """Retorna lista de partições físicas (exclui loop devices)."""
    discos = []
    for part in psutil.disk_partitions(all=False):
        if "loop" in part.device:
            continue
        try:
            usage = psutil.disk_usage(part.mountpoint)
            discos.append({
                "dispositivo":  part.device,
                "mountpoint":   part.mountpoint,
                "fstype":       part.fstype,
                "total_gb":     round(usage.total / (1024 ** 3), 2),
            })
        except PermissionError:
            continue
    return discos


def get_gpu_info() -> list[dict] | None:
    """
    Tenta detectar GPUs NVIDIA via nvidia-smi.
    Retorna None se não houver GPU NVIDIA ou nvidia-smi não instalado.
    """
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0:
            gpus = []
            for line in result.stdout.strip().splitlines():
                parts = line.split(",")
                if len(parts) == 2:
                    gpus.append({
                        "modelo":  parts[0].strip(),
                        "memoria": parts[1].strip(),
                    })
            return gpus if gpus else None
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    return None


def collect() -> dict:
    """Retorna dicionário completo com informações do equipamento."""
    return {
        "mac_address":         get_mac_address(),
        "serial":              get_serial_number(),
        "hostname":            platform.node(),
        "sistema_operacional": f"{platform.system()} {platform.release()}",
        "cpu":                 get_cpu_info(),
        "ram":                 get_ram_info(),
        "discos":              get_disk_info(),
        "gpus":                get_gpu_info(),
    }


if __name__ == "__main__":
    import json
    print(json.dumps(collect(), indent=2, ensure_ascii=False))
