"""
Bot FabriqBeta - Módulo de Configuração
Carrega variáveis de ambiente do arquivo .env
"""
import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    """Configurações do bot carregadas do .env"""

    # Telegram
    TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
    TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

    # Scraping
    SCRAPE_INTERVAL_MINUTES = int(os.getenv("SCRAPE_INTERVAL_MINUTES", "5"))
    MIN_SCORE_ALERT = int(os.getenv("MIN_SCORE_ALERT", "100"))
    HEADLESS_MODE = os.getenv("HEADLESS_MODE", "false").lower() == "true"
    MAX_TOKENS = int(os.getenv("MAX_TOKENS", "25"))

    # URLs
    BASE_URL = "https://fabriq.trade/trending"

    # Diretórios
    DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
    SCREENSHOTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "screenshots")

    @classmethod
    def validate(cls):
        """Valida configurações essenciais"""
        warnings = []

        if not cls.TELEGRAM_BOT_TOKEN:
            warnings.append("⚠️  TELEGRAM_BOT_TOKEN não configurado - alertas desabilitados")
        if not cls.TELEGRAM_CHAT_ID:
            warnings.append("⚠️  TELEGRAM_CHAT_ID não configurado - alertas desabilitados")

        return warnings

    @classmethod
    def telegram_enabled(cls):
        """Verifica se o Telegram está configurado"""
        return bool(cls.TELEGRAM_BOT_TOKEN and cls.TELEGRAM_CHAT_ID)

    @classmethod
    def ensure_dirs(cls):
        """Cria diretórios necessários"""
        os.makedirs(cls.DATA_DIR, exist_ok=True)
        os.makedirs(cls.SCREENSHOTS_DIR, exist_ok=True)
