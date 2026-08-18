"""
config.py
Configurações centrais do backend.
Lidas de variáveis de ambiente com valores padrão para desenvolvimento.
"""

import os

# Banco de dados
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://burnin:burnin@localhost:5432/burnin",
)

# API
API_TITLE = "Burn-in API"
API_VERSION = "2.0.0"
API_DESCRIPTION = "API central do sistema de burn-in de equipamentos."
