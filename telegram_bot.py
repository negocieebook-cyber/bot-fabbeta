"""
Bot FabriqBeta - Integracaoo com Telegram
Envia alertas visuais premium: somente tokens com score >= MIN_SCORE_ALERT
"""
import re
import asyncio
import logging
import threading

from telegram import Bot
from telegram.constants import ParseMode
from telegram.error import TelegramError

from config import Config

logger = logging.getLogger(__name__)


class TelegramNotifier:
    """Envia notificacoes via Telegram"""

    # Medalhas para top 3
    RANK_MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}

    # Loop persistente compartilhado entre todas as instancias
    _loop = None
    _loop_thread = None

    def __init__(self):
        self.enabled = Config.telegram_enabled()
        self.bot = None
        # Suporta múltiplos chat IDs separados por vírgula
        raw_ids = Config.TELEGRAM_CHAT_ID
        self.chat_ids = [cid.strip() for cid in raw_ids.split(",") if cid.strip()] if raw_ids else []

        if self.enabled:
            self.bot = Bot(token=Config.TELEGRAM_BOT_TOKEN)
            self._ensure_loop()
            logger.info(f"Telegram configurado com sucesso para {len(self.chat_ids)} chat(s)")
        else:
            logger.warning("Telegram nao configurado - alertas desabilitados")

    @classmethod
    def _ensure_loop(cls):
        """Garante que o loop persistente esta rodando"""
        if cls._loop is None or cls._loop.is_closed():
            cls._loop = asyncio.new_event_loop()
            cls._loop_thread = threading.Thread(
                target=cls._loop.run_forever, daemon=True
            )
            cls._loop_thread.start()

    def _run_async(self, coro):
        """Executa coroutine de forma sincrona usando loop persistente"""
        self._ensure_loop()
        future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return future.result(timeout=30)

    def _strip_html(self, text):
        """Remove todas as tags HTML para fallback de texto puro"""
        cleaned = re.sub(r'<[^>]+>', '', text)
        return cleaned.replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')

    def send_message(self, message, use_html=True):
        """Envia mensagem via Telegram para todos os chat IDs configurados"""
        if not self.enabled:
            return False

        parse_mode = ParseMode.HTML if use_html else ParseMode.MARKDOWN
        success = False

        for chat_id in self.chat_ids:
            try:
                self._run_async(
                    self.bot.send_message(
                        chat_id=chat_id,
                        text=message,
                        parse_mode=parse_mode,
                        disable_web_page_preview=True,
                    )
                )
                logger.info(f"Mensagem enviada via Telegram para {chat_id}")
                success = True
            except TelegramError as e:
                logger.error(f"Erro Telegram ({parse_mode}) para {chat_id}: {e}")
                # Fallback: remove tags HTML e envia como texto puro
                try:
                    clean_message = self._strip_html(message) if use_html else message
                    self._run_async(
                        self.bot.send_message(
                            chat_id=chat_id,
                            text=clean_message,
                            disable_web_page_preview=True,
                        )
                    )
                    logger.warning(f"Mensagem enviada SEM formatacao (fallback) para {chat_id}")
                    success = True
                except TelegramError as e2:
                    logger.error(f"Erro Telegram (fallback) para {chat_id}: {e2}")

        return success

    # ── Utilidades de limpeza de métricas ──────────────────────

    def _clean_metric(self, value):
        """Remove setas ▲/▼ e quebras de linha, retorna valor limpo e HTML-safe"""
        if not value or value == "N/A":
            return "N/A"
        # Remove setas
        cleaned = re.sub(r'[▲▼]', '', str(value))
        # Pega a última linha que parece um valor (geralmente o valor principal)
        parts = [p.strip() for p in cleaned.split('\n') if p.strip()]
        if not parts:
            return "N/A"
        # Retorna o valor que contém $ ou % ou número
        result = parts[-1]
        for part in parts:
            if '$' in part or '%' in part or re.search(r'\d', part):
                result = part
                break
        # Escapa caracteres HTML perigosos
        return self._html_escape(result)

    def _clean_age(self, value):
        """Extrai a idade principal (primeira linha), HTML-safe"""
        if not value or value == "N/A":
            return "N/A"
        parts = [p.strip() for p in str(value).split('\n') if p.strip()]
        return self._html_escape(parts[0]) if parts else "N/A"

    def _change_emoji(self, change_str):
        """Retorna emoji baseado na variação de preço"""
        if not change_str or change_str == "N/A":
            return ""
        return "🟢" if change_str.startswith("+") else "🔴"

    def _html_escape(self, text):
        """Escapa caracteres especiais do HTML"""
        return (
            str(text)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )

    def _escape_url(self, url):
        """Escapa & em URLs para uso em atributos href do HTML"""
        if not url:
            return url
        return str(url).replace("&", "&amp;")

    # ── Formatação de card do token ───────────────────────────

    def _format_token_card(self, token):
        """Formata um token como card visual (HTML)"""
        rank = token.get("ranking", "?")
        name = self._html_escape(token.get("tokenName", "???"))
        score = self._html_escape(str(token.get("meteoraScore", "?")))
        pool_type = self._html_escape(str(token.get("poolType", "?")))
        links = token.get("links", {})
        metrics = token.get("metrics", {})
        token_address = token.get("tokenAddress", "")

        # Medalha ou número
        medal = self.RANK_MEDALS.get(rank, f"#{rank}")

        # Nome como texto em negrito (sem link)
        name_display = f"<b>{name}</b>"

        # Métricas limpas
        fdv = self._clean_metric(metrics.get("fdv", "N/A"))
        liquidity = self._clean_metric(metrics.get("liquidity", "N/A"))
        holders = self._clean_metric(metrics.get("holders", "N/A"))
        age = self._clean_age(metrics.get("age", "N/A"))
        fees_5m = self._clean_metric(metrics.get("fees_5m", "N/A"))

        vol_5m = self._clean_metric(metrics.get("volume", {}).get("5m", "N/A"))
        vol_24h = self._clean_metric(metrics.get("volume", {}).get("24h", "N/A"))

        changes = metrics.get("changes", {})
        c5m = self._html_escape(str(changes.get("5m", "N/A")))
        c1h = self._html_escape(str(changes.get("1h", "N/A")))
        c6h = self._html_escape(str(changes.get("6h", "N/A")))
        c24h = self._html_escape(str(changes.get("24h", "N/A")))

        # Header do card
        card = f"{medal} {name_display}  「{score}」\n"
        if token_address:
            card += f"┃ 📋 <code>{token_address}</code>\n"
        card += f"┃ 🏷 {pool_type}  ·  ⏳ {age}\n"

        # Métricas principais
        card += f"┃ 💰 FDV: <b>{fdv}</b>\n"
        card += f"┃ 💧 Liq: {liquidity}  ·  👥 {holders}\n"
        card += f"┃ 📊 Vol: {vol_5m} (5m) · {vol_24h} (24h)\n"
        card += f"┃ 💵 Fees 5m: {fees_5m}\n"

        # Variações de preço
        e5 = self._change_emoji(c5m)
        e1 = self._change_emoji(c1h)
        e6 = self._change_emoji(c6h)
        e24 = self._change_emoji(c24h)
        card += f"┃ {e5}{c5m} (5m) · {e1}{c1h} (1h)\n"
        card += f"┃ {e6}{c6h} (6h) · {e24}{c24h} (24h)\n"

        # Links inline
        link_parts = []
        if links.get("meteora"):
            link_parts.append(f'<a href="{self._escape_url(links["meteora"])}">Meteora</a>')
        if links.get("gmgn"):
            link_parts.append(f'<a href="{self._escape_url(links["gmgn"])}">GMGN</a>')
        if links.get("axiom"):
            link_parts.append(f'<a href="{self._escape_url(links["axiom"])}">Axiom</a>')
        if links.get("rugcheck"):
            link_parts.append(f'<a href="{self._escape_url(links["rugcheck"])}">Rug</a>')
        if links.get("twitter"):
            link_parts.append(f'<a href="{self._escape_url(links["twitter"])}">𝕏</a>')

        if link_parts:
            card += f"┗━ 🔗 {' · '.join(link_parts)}\n"

        return card

    # ── Relatório principal ───────────────────────────────────

    def send_scrape_report(self, data, changes=None):
        """Envia relatorio visual - APENAS tokens com score >= MIN_SCORE_ALERT"""
        if not self.enabled:
            return

        tokens = data.get("tokens", [])
        min_score = Config.MIN_SCORE_ALERT
        raw_ts = data.get("timestamp", "")

        # Formata timestamp bonito
        try:
            ts_display = raw_ts[5:16].replace("T", " ")  # "02-25 19:15"
        except Exception:
            ts_display = raw_ts[:19]

        # Filtra apenas tokens com score alto
        high_score_tokens = [
            t for t in tokens
            if self._parse_score(t.get("meteoraScore", "0")) >= min_score
        ]

        if not high_score_tokens:
            logger.info(f"Nenhum token com score >= {min_score} - sem alerta")
            return

        # Header
        msg = "🔥 <b>FABRIQ DEGEN ALERT</b>\n"
        msg += f"⏰ {ts_display}  ·  Score ≥ {min_score}\n"
        msg += f"📋 {len(high_score_tokens)} tokens encontrados\n"
        msg += "━━━━━━━━━━━━━━━━━━━━\n\n"

        # Cards dos tokens
        for t in high_score_tokens:
            msg += self._format_token_card(t)
            msg += "─────────────────\n"

        # Novos tokens detectados
        if changes and not changes.get("is_first_run", True):
            new_tokens = changes.get("new_tokens", [])
            new_high = [
                t for t in new_tokens
                if self._parse_score(t.get("meteoraScore", "0")) >= min_score
            ]
            if new_high:
                msg += "\n⚡ <b>NOVOS TOKENS:</b>\n"
                for t in new_high:
                    n = self._html_escape(t.get('tokenName', '?'))
                    s = t.get('meteoraScore', '?')
                    meteora = self._escape_url(t.get('links', {}).get('meteora'))
                    if meteora:
                        msg += f"  ✦ <a href=\"{meteora}\">{n}</a> (Score: {s})\n"
                    else:
                        msg += f"  ✦ {n} (Score: {s})\n"

        # Footer
        msg += "\n<i>via Fabriq.trade/trending</i>"

        # Trunca se necessario
        if len(msg) > 4000:
            msg = msg[:3950] + "\n\n<i>(truncado)</i>"

        self.send_message(msg, use_html=True)

    def send_startup_message(self):
        """Envia mensagem de inicializacao"""
        msg = (
            "🚀 <b>Bot FabriqBeta Iniciado</b>\n\n"
            f"⏱ Intervalo: {Config.SCRAPE_INTERVAL_MINUTES} min\n"
            f"📊 Score mínimo: {Config.MIN_SCORE_ALERT}\n"
            f"🖥 Modo: {'Headless' if Config.HEADLESS_MODE else 'Visível'}"
        )
        self.send_message(msg, use_html=True)

    def send_error_message(self, error):
        """Envia mensagem de erro"""
        error_text = self._html_escape(str(error)[:500])
        msg = f"⚠️ <b>Erro Bot FabriqBeta</b>\n<code>{error_text}</code>"
        self.send_message(msg, use_html=True)

    def _parse_score(self, score_str):
        """Converte string de score para inteiro"""
        try:
            return int(str(score_str).replace(",", "").replace(".", "").strip())
        except (ValueError, AttributeError):
            return 0
