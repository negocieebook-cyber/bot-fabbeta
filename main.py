"""
Bot FabriqBeta - Ponto de Entrada Principal
Scraper automatizado da aba Degen em fabriq.trade/trending

Uso:
    python main.py                   # Executa em modo continuo (a cada 5 min)
    python main.py --once            # Executa uma vez e sai
    python main.py --interval 10     # Executa a cada 10 minutos
    python main.py --headless        # Executa sem abrir navegador visivel
"""
import os
import sys
import argparse
import logging

# Corrige encoding no terminal Windows
if sys.platform == "win32":
    os.system("chcp 65001 >nul 2>&1")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from colorama import init, Fore, Style

from config import Config
from scraper import FabriqScraper
from data_processor import DataProcessor
from telegram_bot import TelegramNotifier
from scheduler import ScrapingScheduler

# Inicializa colorama para Windows
init(autoreset=True)


def setup_logging():
    """Configura logging"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(message)s",
        datefmt="%H:%M:%S",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler("bot_fabriq.log", encoding="utf-8"),
        ],
    )


def print_banner():
    """Exibe banner de inicializacao"""
    print(f"""
{Fore.YELLOW}========================================================
  Bot FabriqBeta - Degen Scraper
  Fabriq.trade/trending - Aba Degen
  
  [*] Meteora Score Tracker
  [*] Alertas via Telegram
  [*] Armazenamento em JSON
========================================================{Style.RESET_ALL}
""")


def run_once(headless=None):
    """Executa uma unica coleta"""
    print(f"\n{Fore.GREEN}>> Modo: Execucao Unica{Style.RESET_ALL}\n")

    processor = DataProcessor()
    notifier = TelegramNotifier()

    scraper = FabriqScraper(headless=headless)
    data = scraper.scrape()

    if data.get("tokens"):
        filepath = processor.save_to_json(data)
        changes = processor.compare_with_previous(data)
        notifier.send_scrape_report(data, changes)

        print(f"\n{Fore.GREEN}{'='*60}")
        print(f"COLETA CONCLUIDA")
        print(f"{'='*60}{Style.RESET_ALL}")
        print(f"Total de tokens: {data['total_tokens']}")
        print(f"Dados salvos em: {filepath}")

        if data["tokens"]:
            print(f"\n{Fore.YELLOW}Top 5 por Meteora Score:{Style.RESET_ALL}")
            top = processor.get_top_tokens(data, 5)
            for t in top:
                score = t.get("meteoraScore", "N/A")
                name = t.get("tokenName", "N/A")
                gmgn = t.get("links", {}).get("gmgn", "Sem link")
                print(
                    f"  {Fore.WHITE}#{t.get('ranking', '?'):>2}"
                    f"  {Fore.CYAN}{name:<20}"
                    f"  {Fore.YELLOW}Score: {score:>8}"
                    f"  {Style.RESET_ALL}{gmgn}"
                )
    else:
        print(f"\n{Fore.RED}ERRO: Nenhum dado extraido!{Style.RESET_ALL}")
        if data.get("error"):
            print(f"   Erro: {data['error']}")


def run_continuous(interval=None, headless=None):
    """Executa em modo continuo com scheduler"""
    interval_val = interval or Config.SCRAPE_INTERVAL_MINUTES
    print(f"\n{Fore.GREEN}>> Modo: Continuo (a cada {interval_val} minutos){Style.RESET_ALL}\n")

    scheduler = ScrapingScheduler(interval_minutes=interval, headless=headless)
    scheduler.start()


def main():
    """Ponto de entrada principal"""
    parser = argparse.ArgumentParser(
        description="Bot FabriqBeta - Scraper da aba Degen em fabriq.trade/trending",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemplos:
  python main.py                    Executa continuamente (a cada 5 min)
  python main.py --once             Executa uma vez e sai
  python main.py --interval 10     Executa a cada 10 minutos
  python main.py --headless         Sem interface grafica do navegador
  python main.py --once --headless  Uma vez, sem interface
        """
    )

    parser.add_argument(
        "--once", action="store_true",
        help="Executa uma unica coleta e sai"
    )
    parser.add_argument(
        "--interval", type=int, default=None,
        help=f"Intervalo entre coletas em minutos (padrao: {Config.SCRAPE_INTERVAL_MINUTES})"
    )
    parser.add_argument(
        "--headless", action="store_true",
        help="Executa navegador sem interface grafica"
    )

    args = parser.parse_args()

    setup_logging()
    print_banner()
    Config.ensure_dirs()

    warnings = Config.validate()
    for w in warnings:
        print(f"{Fore.YELLOW}{w}{Style.RESET_ALL}")

    if warnings:
        print()

    headless = args.headless or Config.HEADLESS_MODE

    if args.once:
        run_once(headless=headless)
    else:
        run_continuous(interval=args.interval, headless=headless)


if __name__ == "__main__":
    main()
