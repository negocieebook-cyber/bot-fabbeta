"""
Bot FabriqBeta - Processamento e Armazenamento de Dados
Salva dados em JSON e compara entre coletas
"""
import os
import json
import glob
import logging
from datetime import datetime

from config import Config

logger = logging.getLogger(__name__)


class DataProcessor:
    """Processa, armazena e compara dados de tokens"""

    def __init__(self):
        Config.ensure_dirs()

    def save_to_json(self, data):
        """Salva dados da coleta em arquivo JSON com timestamp"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"fabriq_degen_{timestamp}.json"
        filepath = os.path.join(Config.DATA_DIR, filename)

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

        logger.info(f"💾 Dados salvos em: {filepath}")
        return filepath

    def get_latest_data(self):
        """Lê o arquivo JSON mais recente"""
        pattern = os.path.join(Config.DATA_DIR, "fabriq_degen_*.json")
        files = sorted(glob.glob(pattern))

        if not files:
            return None

        latest_file = files[-1]
        with open(latest_file, "r", encoding="utf-8") as f:
            return json.load(f)

    def get_previous_data(self):
        """Lê o penúltimo arquivo JSON (para comparação)"""
        pattern = os.path.join(Config.DATA_DIR, "fabriq_degen_*.json")
        files = sorted(glob.glob(pattern))

        if len(files) < 2:
            return None

        previous_file = files[-2]
        with open(previous_file, "r", encoding="utf-8") as f:
            return json.load(f)

    def compare_with_previous(self, current_data):
        """Compara dados atuais com a coleta anterior"""
        previous_data = self.get_previous_data()

        if not previous_data:
            return {
                "new_tokens": [],
                "removed_tokens": [],
                "score_changes": [],
                "ranking_changes": [],
                "is_first_run": True,
            }

        # Monta dicts indexados por nome
        prev_tokens = {}
        for t in previous_data.get("tokens", []):
            name = t.get("tokenName")
            if name:
                prev_tokens[name] = t

        curr_tokens = {}
        for t in current_data.get("tokens", []):
            name = t.get("tokenName")
            if name:
                curr_tokens[name] = t

        prev_names = set(prev_tokens.keys())
        curr_names = set(curr_tokens.keys())

        # Tokens novos
        new_tokens = [curr_tokens[n] for n in (curr_names - prev_names)]

        # Tokens removidos
        removed_tokens = [prev_tokens[n] for n in (prev_names - curr_names)]

        # Mudanças de score
        score_changes = []
        for name in curr_names & prev_names:
            curr_score = self._parse_score(curr_tokens[name].get("meteoraScore", "0"))
            prev_score = self._parse_score(prev_tokens[name].get("meteoraScore", "0"))

            if curr_score != prev_score:
                score_changes.append({
                    "tokenName": name,
                    "previousScore": prev_score,
                    "currentScore": curr_score,
                    "change": curr_score - prev_score,
                    "changePercent": (
                        round((curr_score - prev_score) / prev_score * 100, 1)
                        if prev_score > 0 else 0
                    ),
                })

        # Mudanças de ranking
        ranking_changes = []
        for name in curr_names & prev_names:
            curr_rank = curr_tokens[name].get("ranking", 0)
            prev_rank = prev_tokens[name].get("ranking", 0)

            if curr_rank != prev_rank:
                ranking_changes.append({
                    "tokenName": name,
                    "previousRank": prev_rank,
                    "currentRank": curr_rank,
                    "change": prev_rank - curr_rank,  # Positivo = subiu
                })

        return {
            "new_tokens": new_tokens,
            "removed_tokens": removed_tokens,
            "score_changes": sorted(
                score_changes, key=lambda x: abs(x["change"]), reverse=True
            ),
            "ranking_changes": sorted(
                ranking_changes, key=lambda x: abs(x["change"]), reverse=True
            ),
            "is_first_run": False,
        }

    def _parse_score(self, score_str):
        """Converte string de score para inteiro (ex: '3,859' -> 3859)"""
        try:
            return int(str(score_str).replace(",", "").replace(".", "").strip())
        except (ValueError, AttributeError):
            return 0

    def cleanup_old_files(self, max_files=100):
        """Remove arquivos JSON antigos mantendo apenas os más recentes"""
        pattern = os.path.join(Config.DATA_DIR, "fabriq_degen_*.json")
        files = sorted(glob.glob(pattern))

        if len(files) <= max_files:
            return 0

        files_to_remove = files[: len(files) - max_files]
        for f in files_to_remove:
            os.remove(f)

        removed = len(files_to_remove)
        logger.info(f"🗑️  Removidos {removed} arquivos antigos")
        return removed

    def get_top_tokens(self, data, n=10):
        """Retorna os top N tokens por score"""
        tokens = data.get("tokens", [])
        sorted_tokens = sorted(
            tokens,
            key=lambda x: self._parse_score(x.get("meteoraScore", "0")),
            reverse=True,
        )
        return sorted_tokens[:n]
