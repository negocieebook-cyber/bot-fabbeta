"""
Bot FabriqBeta - Agendador de Coletas
Executa scraping periodicamente usando APScheduler
Mantem o navegador aberto entre coletas para evitar Cloudflare repetido
"""
import logging
import signal
import sys
from datetime import datetime

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.interval import IntervalTrigger

from config import Config
from scraper import FabriqScraper
from data_processor import DataProcessor
from telegram_bot import TelegramNotifier

logger = logging.getLogger(__name__)


class ScrapingScheduler:
    """Gerencia coletas periodicas com navegador persistente"""

    def __init__(self, interval_minutes=None, headless=None):
        self.interval = interval_minutes or Config.SCRAPE_INTERVAL_MINUTES
        self.headless = headless
        self.processor = DataProcessor()
        self.notifier = TelegramNotifier()
        self.scheduler = BlockingScheduler()
        self.run_count = 0

        signal.signal(signal.SIGINT, self._signal_handler)

    def _signal_handler(self, signum, frame):
        """Trata sinal de interrupcao"""
        logger.info("\nInterrupcao detectada! Parando...")
        self.stop()
        sys.exit(0)

    def job_scrape(self):
        """Job de scraping - navegador fica aberto entre coletas"""
        self.run_count += 1
        logger.info(f"\n{'='*60}")
        logger.info(f"Coleta #{self.run_count} - {datetime.now().strftime('%H:%M:%S')}")
        logger.info(f"{'='*60}")

        try:
            # keep_alive=True: NAO fecha o navegador apos o scraping
            scraper = FabriqScraper(headless=self.headless, keep_alive=True)
            data = scraper.scrape()

            if data.get("tokens"):
                filepath = self.processor.save_to_json(data)
                changes = self.processor.compare_with_previous(data)
                self.notifier.send_scrape_report(data, changes)
                self.processor.cleanup_old_files(max_files=200)

                new_count = len(changes.get("new_tokens", []))
                if new_count > 0:
                    logger.info(f"{new_count} token(s) novo(s) detectado(s)!")

                logger.info(f"Coleta #{self.run_count} concluida com sucesso")
            else:
                logger.warning(f"Coleta #{self.run_count} sem dados!")
                if data.get("error"):
                    self.notifier.send_error_message(data["error"])

        except Exception as e:
            logger.error(f"Erro na coleta #{self.run_count}: {e}")
            self.notifier.send_error_message(e)

    def start(self):
        """Inicia o scheduler"""
        logger.info(f"Scheduler: a cada {self.interval} minutos")
        logger.info(f"Modo: {'Headless' if self.headless else 'Visivel'}")
        logger.info(f"Score minimo para alerta: {Config.MIN_SCORE_ALERT}")
        logger.info(f"Pressione Ctrl+C para parar\n")

        self.notifier.send_startup_message()

        # Executa imediatamente a primeira vez
        self.job_scrape()

        # Agenda coletas periodicas
        self.scheduler.add_job(
            self.job_scrape,
            trigger=IntervalTrigger(minutes=self.interval),
            id="fabriq_scrape",
            name="Fabriq Degen Scraping",
            max_instances=1,
        )

        try:
            self.scheduler.start()
        except (KeyboardInterrupt, SystemExit):
            logger.info("Scheduler parado")
        finally:
            # Fecha o navegador ao parar
            FabriqScraper.close_shared()

    def stop(self):
        """Para o scheduler e fecha o navegador"""
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)
        FabriqScraper.close_shared()
        logger.info("Scheduler parado com sucesso")
