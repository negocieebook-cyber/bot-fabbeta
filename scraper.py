"""
Bot FabriqBeta - Scraper Principal
Extrai dados da aba Degen em fabriq.trade/trending usando Selenium

Estrategia Cloudflare:
  O navegador fica ABERTO entre as coletas. O usuario resolve o
  Cloudflare UMA VEZ na primeira coleta, e o navegador mantido
  aberto reutiliza a sessao nas coletas seguintes.
"""
import re
import os
import time
import logging
from datetime import datetime

import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException

from config import Config

logger = logging.getLogger(__name__)


class FabriqScraper:
    """Scraper para a aba Degen do Fabriq.trade"""

    # Driver compartilhado entre coletas (nao fechar entre runs!)
    _shared_driver = None

    def __init__(self, headless=None, keep_alive=False):
        self.headless = headless if headless is not None else Config.HEADLESS_MODE
        self.base_url = Config.BASE_URL
        self.keep_alive = keep_alive  # Se True, nao fecha o driver no final
        self.profile_dir = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "chrome_profile"
        )

    def _get_driver(self):
        """Retorna o driver existente ou cria um novo"""
        if FabriqScraper._shared_driver:
            try:
                # Testa se o driver ainda funciona
                _ = FabriqScraper._shared_driver.title
                logger.info("Reutilizando navegador existente")
                return FabriqScraper._shared_driver
            except Exception:
                logger.info("Driver antigo nao responde, criando novo...")
                FabriqScraper._shared_driver = None

        return self._init_driver()

    def _init_driver(self):
        """Inicializa o Chrome com perfil persistente"""
        logger.info("Inicializando navegador...")
        options = uc.ChromeOptions()

        if self.headless:
            options.add_argument("--headless=new")

        options.add_argument(f"--user-data-dir={self.profile_dir}")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--window-size=1920,1080")

        driver = uc.Chrome(options=options, version_main=145)
        driver.set_page_load_timeout(90)
        FabriqScraper._shared_driver = driver
        logger.info("Navegador inicializado com sucesso")
        return driver

    def _is_cloudflare_page(self, driver):
        """Verifica se estamos na pagina de challenge do Cloudflare"""
        try:
            title = driver.title.lower()
            page_source = driver.page_source[:3000].lower()
            return (
                "just a moment" in title
                or "cloudflare" in title
                or "challenge-platform" in page_source
                or "confirme que" in page_source
            )
        except Exception:
            return False

    def _wait_for_cloudflare(self, driver):
        """
        Aguarda Cloudflare ser resolvido pelo usuario.
        O navegador fica aberto entre coletas, entao so precisa
        resolver UMA VEZ enquanto o bot estiver rodando.
        """
        logger.info("Verificando Cloudflare...")
        time.sleep(4)

        if not self._is_cloudflare_page(driver):
            logger.info("Cloudflare OK - pagina carregou direto!")
            return True

        logger.info("=" * 55)
        logger.info("CLOUDFLARE DETECTADO!")
        logger.info("Clique no checkbox no navegador Chrome")
        logger.info("O bot continua automaticamente apos a verificacao")
        logger.info("=" * 55)

        # Aguarda ate 180 segundos
        max_wait = 180
        start = time.time()
        while time.time() - start < max_wait:
            if not self._is_cloudflare_page(driver):
                logger.info("Cloudflare resolvido com sucesso!")
                time.sleep(2)
                return True
            time.sleep(2)

        logger.error("Timeout esperando Cloudflare (180s)")
        return False

    def _navigate_to_degen(self, driver):
        """Navega ate a aba Degen"""
        logger.info(f"Navegando para {self.base_url}...")
        driver.get(self.base_url)

        if not self._wait_for_cloudflare(driver):
            self._save_screenshot(driver, "error_cloudflare")
            raise Exception("Cloudflare nao resolvido")

        # Aguarda tabela carregar
        logger.info("Aguardando tabela carregar...")
        try:
            WebDriverWait(driver, 45).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "table[data-slot='table']"))
            )
            logger.info("Tabela encontrada!")
        except TimeoutException:
            try:
                WebDriverWait(driver, 15).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, "table"))
                )
                logger.info("Tabela encontrada (seletor generico)")
            except TimeoutException:
                self._save_screenshot(driver, "error_no_table")
                raise Exception("Tabela nao encontrada na pagina")

        # Clica na aba Degen
        logger.info("Procurando aba 'Degen'...")
        time.sleep(2)

        degen_clicked = False
        try:
            buttons = driver.find_elements(By.TAG_NAME, "button")
            for btn in buttons:
                if btn.text.strip().lower() == "degen":
                    btn.click()
                    degen_clicked = True
                    logger.info("Aba 'Degen' clicada!")
                    break
        except Exception as e:
            logger.warning(f"Erro ao procurar aba Degen: {e}")

        if not degen_clicked:
            try:
                links = driver.find_elements(By.TAG_NAME, "a")
                for link in links:
                    if "degen" in link.text.strip().lower():
                        link.click()
                        degen_clicked = True
                        logger.info("Aba 'Degen' clicada (via link)!")
                        break
            except Exception:
                pass

        if not degen_clicked:
            logger.warning("Aba 'Degen' nao encontrada - pode ja estar selecionada")

        time.sleep(3)
        return True

    def _extract_token_name(self, text):
        """Extrai o nome do token usando regex com fallbacks"""
        # Tenta padrão de par (ex: TOKEN-SOL, TOKEN-USDC)
        match = re.search(r'([A-Z0-9]+-(?:SOL|USDC))', text)
        if match:
            return match.group(1)

        # Fallback: pega a primeira linha significativa do texto
        lines = [l.strip() for l in text.split('\n') if l.strip()]
        skip_words = {'DLMM', 'DAMM V2', 'DAMM', 'V2', 'SOL', 'USDC', ''}
        for line in lines:
            # Ignora labels de pool type
            if line.upper() in skip_words:
                continue
            # Ignora métricas numéricas
            if re.match(r'^[\d\$%,.\s▲▼+-]+$', line):
                continue
            # Ignora endereços abreviados
            if '...' in line or '…' in line:
                continue
            # Ignora endereços Solana (base58 longo)
            if re.match(r'^[A-Za-z0-9]{15,}$', line):
                continue
            clean = line.strip()
            if clean and 2 <= len(clean) <= 25:
                return clean

        return None

    def _extract_links(self, cell):
        """Extrai todos os links relevantes de uma celula"""
        links = {
            "meteora": None, "gmgn": None, "axiom": None,
            "twitter": None, "rugcheck": None, "telegram": None,
            "website": None,
        }
        try:
            all_links = cell.find_elements(By.TAG_NAME, "a")
            for link_el in all_links:
                href = link_el.get_attribute("href") or ""
                if "app.meteora.ag" in href:
                    links["meteora"] = href
                elif "gmgn.ai" in href:
                    links["gmgn"] = href
                elif "axiom.trade" in href:
                    links["axiom"] = href
                elif "x.com" in href:
                    links["twitter"] = href
                elif "rugcheck.xyz" in href:
                    links["rugcheck"] = href
                elif "t.me" in href:
                    links["telegram"] = href
                elif href and not any(d in href for d in [
                    "x.com", "meteora.ag", "gmgn.ai",
                    "axiom.trade", "rugcheck.xyz", "t.me", "tiktok.com"
                ]):
                    links["website"] = href
        except Exception as e:
            logger.warning(f"Erro ao extrair links: {e}")
        return links

    def _extract_token_address(self, links):
        """Extrai o endereco do token a partir dos links"""
        if links.get("axiom"):
            match = re.search(r'/t/([A-Za-z0-9]+)/', links["axiom"])
            if match:
                return match.group(1)
        if links.get("gmgn"):
            match = re.search(r'DtoC7kb5_([A-Za-z0-9]+)', links["gmgn"])
            if match:
                return match.group(1)
        if links.get("rugcheck"):
            match = re.search(r'/tokens/([A-Za-z0-9]+)', links["rugcheck"])
            if match:
                return match.group(1)
        return None

    def _extract_tokens(self, driver):
        """Extrai todos os tokens da tabela"""
        tokens = []
        try:
            table = driver.find_element(By.CSS_SELECTOR, "table[data-slot='table']")
        except NoSuchElementException:
            try:
                table = driver.find_element(By.CSS_SELECTOR, "table")
            except NoSuchElementException:
                logger.error("Tabela nao encontrada!")
                return tokens

        rows = table.find_elements(By.CSS_SELECTOR, "tbody tr")
        logger.info(f"Encontradas {len(rows)} linhas na tabela")

        for i, row in enumerate(rows):
            try:
                cells = row.find_elements(By.TAG_NAME, "td")
                if len(cells) < 3:
                    continue

                ranking = cells[0].text.strip() if len(cells) > 0 else "N/A"
                token_cell = cells[1] if len(cells) > 1 else None
                token_text = token_cell.text if token_cell else ""

                # Debug: log do texto bruto da célula
                logger.info(f"  Celula {i+1} texto bruto: {repr(token_text[:100])}")

                # Tenta extrair nome do token de múltiplas formas
                token_name = None

                # Estratégia 1: Buscar em elementos filhos específicos (spans, divs, p)
                if token_cell and not token_name:
                    try:
                        child_elements = token_cell.find_elements(
                            By.CSS_SELECTOR, "span, div, p, a"
                        )
                        for el in child_elements:
                            el_text = el.text.strip()
                            href = el.get_attribute("href") or ""
                            # Ignora elementos que são links externos
                            if href and any(d in href for d in [
                                "meteora.ag", "gmgn.ai", "axiom.trade",
                                "rugcheck.xyz", "x.com", "t.me", "tiktok"
                            ]):
                                continue
                            # Ignora labels de pool type
                            if el_text.upper() in {'DLMM', 'DAMM V2', 'DAMM', 'V2', ''}:
                                continue
                            # Ignora textos muito curtos ou numéricos
                            if len(el_text) < 2 or el_text.startswith('$'):
                                continue
                            # Ignora endereços abreviados (contém "...")
                            if '...' in el_text or '…' in el_text:
                                continue
                            # Ignora endereços Solana (strings base58 longas)
                            if re.match(r'^[A-Za-z0-9]{15,}$', el_text):
                                continue
                            # Ignora textos com quebras de linha (provavelmente conteúdo misto)
                            first_line = el_text.split('\n')[0].strip()
                            if not first_line or len(first_line) < 2:
                                continue
                            # Filtra de novo após pegar primeira linha
                            if '...' in first_line or re.match(r'^[A-Za-z0-9]{15,}$', first_line):
                                continue
                            if first_line.upper() in {'DLMM', 'DAMM V2', 'DAMM', 'V2'}:
                                continue
                            # Se parece um nome de token (curto, legível)
                            if len(first_line) <= 25:
                                token_name = first_line
                                logger.info(f"    Nome via elemento filho: {token_name}")
                                break
                    except Exception as e:
                        logger.warning(f"    Erro buscando nome em elementos: {e}")

                # Estratégia 2: Buscar alt/title na imagem
                if token_cell and not token_name:
                    try:
                        img = token_cell.find_element(By.TAG_NAME, "img")
                        alt = img.get_attribute("alt") or ""
                        if alt.strip() and len(alt.strip()) >= 2:
                            token_name = alt.strip()
                            logger.info(f"    Nome via img alt: {token_name}")
                    except (NoSuchElementException, Exception):
                        pass

                # Estratégia 3: Regex no texto (padrão TOKEN-SOL)
                if not token_name:
                    token_name = self._extract_token_name(token_text)
                    if token_name:
                        logger.info(f"    Nome via regex: {token_name}")

                pool_match = re.search(r'(DLMM|DAMM V2)', token_text)
                pool_type = pool_match.group(1) if pool_match else "N/A"

                if pool_type == "DAMM V2":
                    logger.info(f"  Ignorando token {token_name or 'N/A'} por ser pool DAMM V2")
                    continue

                token_image = None
                if token_cell:
                    try:
                        img = token_cell.find_element(By.TAG_NAME, "img")
                        token_image = img.get_attribute("src")
                    except NoSuchElementException:
                        pass

                links = self._extract_links(token_cell) if token_cell else {}
                token_address = self._extract_token_address(links)
                meteora_score = cells[2].text.strip() if len(cells) > 2 else "N/A"
                age = cells[4].text.strip() if len(cells) > 4 else "N/A"
                fdv = cells[5].text.strip() if len(cells) > 5 else "N/A"
                liquidity = cells[6].text.strip() if len(cells) > 6 else "N/A"
                holders = cells[7].text.strip() if len(cells) > 7 else "N/A"
                fees_5m = cells[8].text.strip() if len(cells) > 8 else "N/A"
                change_5m = cells[9].text.strip() if len(cells) > 9 else "N/A"
                change_1h = cells[10].text.strip() if len(cells) > 10 else "N/A"
                change_6h = cells[11].text.strip() if len(cells) > 11 else "N/A"
                change_24h = cells[12].text.strip() if len(cells) > 12 else "N/A"
                volume_5m = cells[13].text.strip() if len(cells) > 13 else "N/A"
                volume_24h = cells[14].text.strip() if len(cells) > 14 else "N/A"
                apr_5m = cells[15].text.strip() if len(cells) > 15 else "N/A"
                apr_24h = cells[16].text.strip() if len(cells) > 16 else "N/A"
                apr_yearly = cells[17].text.strip() if len(cells) > 17 else "N/A"

                token_data = {
                    "ranking": int(ranking) if ranking.isdigit() else i + 1,
                    "tokenName": token_name or f"Token_{i + 1}",
                    "meteoraScore": meteora_score,
                    "poolType": pool_type,
                    "tokenImage": token_image,
                    "tokenAddress": token_address,
                    "links": links,
                    "metrics": {
                        "age": age, "fdv": fdv, "liquidity": liquidity,
                        "holders": holders, "fees_5m": fees_5m,
                        "changes": {"5m": change_5m, "1h": change_1h, "6h": change_6h, "24h": change_24h},
                        "volume": {"5m": volume_5m, "24h": volume_24h},
                        "apr": {"5m": apr_5m, "24h": apr_24h, "yearly": apr_yearly},
                    },
                }
                tokens.append(token_data)
                logger.info(f"  #{token_data['ranking']:>2} | {token_data['tokenName']:<20} | Score: {meteora_score:>8}")

            except Exception as e:
                logger.warning(f"Erro ao processar linha {i + 1}: {e}")
                continue

        return tokens

    def _save_screenshot(self, driver, name):
        """Salva screenshot para debug"""
        Config.ensure_dirs()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(Config.SCREENSHOTS_DIR, f"{name}_{timestamp}.png")
        try:
            driver.save_screenshot(path)
            logger.info(f"Screenshot salvo: {path}")
        except Exception:
            pass

    def scrape(self):
        """Executa o scraping completo e retorna lista de tokens"""
        timestamp = datetime.now().isoformat()
        logger.info("=" * 60)
        logger.info(f"Iniciando scraping - {timestamp}")
        logger.info("=" * 60)

        driver = None
        try:
            driver = self._get_driver()
            self._navigate_to_degen(driver)
            self._save_screenshot(driver, "degen_page")
            tokens = self._extract_tokens(driver)

            logger.info("=" * 60)
            logger.info(f"Scraping concluido! Total de tokens: {len(tokens)}")
            logger.info("=" * 60)

            return {
                "timestamp": timestamp,
                "source": "fabriq.trade/trending/degen",
                "total_tokens": len(tokens),
                "tokens": tokens,
            }

        except Exception as e:
            logger.error(f"Erro durante o scraping: {e}")
            if driver:
                self._save_screenshot(driver, "error_scraping")
            return {
                "timestamp": timestamp,
                "source": "fabriq.trade/trending/degen",
                "total_tokens": 0,
                "tokens": [],
                "error": str(e),
            }

        finally:
            # Fecha driver APENAS se nao esta em modo keep_alive
            if not self.keep_alive:
                self.close()

    def close(self):
        """Fecha o navegador"""
        if FabriqScraper._shared_driver:
            try:
                FabriqScraper._shared_driver.quit()
                logger.info("Navegador fechado")
            except Exception:
                pass
            FabriqScraper._shared_driver = None

    @classmethod
    def close_shared(cls):
        """Fecha o driver compartilhado"""
        if cls._shared_driver:
            try:
                cls._shared_driver.quit()
            except Exception:
                pass
            cls._shared_driver = None
