# bot/parser.py
import argparse
import json
import sys
import time
from pathlib import Path
from typing import List, Tuple, Set
from datetime import datetime, date

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import NoSuchElementException, TimeoutException, WebDriverException
from selenium.webdriver.edge.options import Options as EdgeOptions
from selenium.webdriver.edge.service import Service as EdgeService
from webdriver_manager.microsoft import EdgeChromiumDriverManager

from config import (
    SEL, HUMAN_DELAY_RANGE, DELAY_AFTER_LOGIN, MAX_VACANCIES_PER_RUN,
    USE_REMOTE, REMOTE_WEBDRIVER_URL,
    DEFAULT_COVER_SIGNATURE, APPLICANT_NAME, RELEVANCE_THRESHOLD,
    DAILY_APPLY_CAP, WORKING_HOURS, COOLDOWN_AFTER_APPLY,
    PERSISTENT_PROFILE_DIR,
)
from bot.throttle import Throttler

# --- БД (логи) ---
from db.database import engine, SessionLocal
from db.models import Base, ApplyLog
Base.metadata.create_all(bind=engine)

# ——— ключевые навыки / релевантность ———
KEYWORDS: Set[str] = {
    "python", "fastapi", "flask", "backend", "pandas", "numpy", "matplotlib", "openpyxl", 
    "pytest", "git", "sql", "postgresql", "mysql", "sqlite", "rest", "linux", 
    "docer", "selenium", "beautifulsoup", "aiogram", "llama.cpp", "ai engineer",
    "llm agents", "llm engineer", "rag", "llm", "fine-tuning", "fine tuning"
}

APPLY_SELECTORS = [
    '[data-qa="vacancy-response-link-top"]',
    '[data-qa="vacancy-response-link-bottom"]',
    '[data-qa="vacancy-response-link-view-in-updated"]',
]

# возможные индикаторы тестов/анкеты вместо отклика
TEST_HINT_SELECTORS = [
    '[data-qa*="test"]',
    '[data-qa*="assessment"]',
    'a[href*="assessment"]',
    'a[href*="test"]',
    'button:contains("тест")',
]
TEST_HINT_TEXTS = ("тест", "assessment", "опрос", "анкета", "quiz")


def score_relevance(title: str, body: str) -> float:
    t = (title or "").lower()
    b = (body or "").lower()
    hits_title = sum(1 for kw in KEYWORDS if kw in t)
    hits_body = sum(1 for kw in KEYWORDS if kw in b)
    return (hits_title * 2 + hits_body) / max(8, len(KEYWORDS) * 2)


def build_letter(matched_skills: Set[str]) -> str:
    line = ", ".join(sorted(matched_skills)[:6]) or "Python и web-фреймворки (Django/FastAPI)"
    name_prefix = f"Меня зовут {APPLICANT_NAME}. " if APPLICANT_NAME else ""
    return (
        "Здравствуйте!\n\n"
        f"{name_prefix}Я Python разработчик с опытом более 4 лет. "
        f"Подхожу под вакансию благодаря опыту с {line}. "
        "Работал с микросервисами, интеграциями (REST API), DevOps-практиками (Docker, Kubernetes). "
        "Также развиваюсь в направлении AI Engineering: работаю с данными и локальными LLM (Ollama, LM Studio), экспериментирую с интеграцией моделей в прикладные задачи. "
        "Буду рад обсудить задачи и формат сотрудничества.\n\n"
        f"{DEFAULT_COVER_SIGNATURE}"
    )


class HHParser:
    def __init__(self, use_remote: bool = USE_REMOTE):
        self.th = Throttler(HUMAN_DELAY_RANGE)
        self.driver: WebDriver = self._init_driver(use_remote)

    # ————— driver init —————
    def _init_driver(self, use_remote: bool) -> WebDriver:
        if use_remote:
            caps = {"browserName": "MicrosoftEdge"}
            driver = webdriver.Remote(command_executor=REMOTE_WEBDRIVER_URL, desired_capabilities=caps)
            driver.set_window_size(1440, 900)
            return driver

        opts = EdgeOptions()
        opts.add_argument("--log-level=3")
        opts.add_experimental_option("excludeSwitches", ["enable-logging"])
        opts.add_argument("--start-maximized")
        opts.add_argument("--disable-blink-features=AutomationControlled")
        opts.add_experimental_option("excludeSwitches", ["enable-automation"])
        opts.add_experimental_option("useAutomationExtension", False)

        # ВАЖНО: используем постоянный профиль — куки сохраняются между запусками
        persistent = Path(PERSISTENT_PROFILE_DIR)
        persistent.mkdir(parents=True, exist_ok=True)
        opts.add_argument(f"--user-data-dir={str(persistent)}")
        # Edge сам создаст Default; можно явно указать
        opts.add_argument("--profile-directory=Default")

        local_driver = Path(__file__).parent / "msedgedriver.exe"
        try:
            if local_driver.exists():
                service = EdgeService(str(local_driver))
                return webdriver.Edge(service=service, options=opts)
            path = EdgeChromiumDriverManager().install()
            service = EdgeService(path, log_output="NUL")
            return webdriver.Edge(service=service, options=opts)
        except WebDriverException as e:
            raise RuntimeError(f"Не удалось запустить Edge: {e}")

    # ————— helpers —————
    def _wait(self, cond, timeout=10):
        return WebDriverWait(self.driver, timeout).until(cond)

    def _highlight(self, el):
        try:
            self.driver.execute_script("arguments[0].style.outline='2px solid red'", el)
        except Exception:
            pass

    def _scroll_into_view(self, el):
        try:
            self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", el)
        except Exception:
            pass

    # ————— auth —————
    def is_logged_in(self) -> bool:
        try:
            self.driver.find_element(By.CSS_SELECTOR, '[data-qa="mainmenu_applicantProfile"]')
            return True
        except NoSuchElementException:
            pass
        try:
            self.driver.find_element(By.CSS_SELECTOR, SEL["login_link"])
            return False
        except NoSuchElementException:
            return True

    def ensure_login(self):
        self.driver.get("https://hh.ru/")
        self.th.human_delay(1.8, 2.6)
        if not self.is_logged_in():
            print("🔑 Не авторизован: войди в hh.ru в этом окне и нажми Enter.")
            input()
            if not self.is_logged_in():
                raise RuntimeError("Не получилось авторизоваться. Проверь логин и попробуй снова.")
            self.th.human_delay(*DELAY_AFTER_LOGIN)

    # ————— search —————
    def search_links(self, query: str, pages: int = 1) -> List[str]:
        links = []
        for page in range(pages):
            url = f"https://hh.ru/search/vacancy?text={query}&area=1&page={page}"  # &area=1 - Москва
            self.driver.get(url)
            self.th.human_delay(2.4, 4.6)

            if "captcha" in self.driver.current_url.lower():
                print("⚠️ Капча — стоп.")
                break

            items = self.driver.find_elements(By.CSS_SELECTOR, SEL["serp_title_links"])
            page_links = [i.get_attribute("href") for i in items if i.get_attribute("href")]
            links.extend(page_links)
            if len(links) >= MAX_VACANCIES_PER_RUN:
                break
            self.th.human_delay()
        return links[:MAX_VACANCIES_PER_RUN]

    def fetch_vacancy_text(self) -> Tuple[str, str]:
        title = self.driver.title or ""
        try:
            desc = self.driver.find_element(By.CSS_SELECTOR, SEL["vacancy_description"]).text
        except NoSuchElementException:
            desc = ""
        return title, desc

    # ————— apply —————
    def _find_apply_button(self):
        # вернём первый кликабельный «Откликнуться»
        for css in APPLY_SELECTORS:
            try:
                btn = WebDriverWait(self.driver, 5).until(
                    EC.element_to_be_clickable((By.CSS_SELECTOR, css))
                )
                return btn
            except TimeoutException:
                continue
        return None

    def _has_test_instead_of_apply(self) -> bool:
        # быстрые эвристики: ищем кнопки/ссылки с «тест/assessment/анкета» или похожими
        try:
            # по тексту
            candidates = self.driver.find_elements(By.XPATH, "//a|//button")
            for el in candidates[:50]:
                try:
                    t = (el.text or "").strip().lower()
                    if any(h in t for h in TEST_HINT_TEXTS):
                        return True
                except Exception:
                    pass
        except Exception:
            pass
        # по часто встречающимся селекторам
        for css in TEST_HINT_SELECTORS:
            try:
                if self.driver.find_elements(By.CSS_SELECTOR, css):
                    return True
            except Exception:
                pass
        return False


    def apply_with_letter(self, letter_text: str) -> bool:
        btn = self._find_apply_button()
        if not btn:
            print("   DEBUG: кнопка отклика не найдена")
            return False
        try:
            self._scroll_into_view(btn)
            self._highlight(btn)
            btn.click()
            self.th.human_delay(1.2, 2.2)

            # --------------------------------------------------
            # 1. Ищем поле письма.
            # Если его нет — нажимаем «Добавить сопроводительное»
            # --------------------------------------------------
            ta = None
            letter_selector = SEL["letter_textarea"]

            try:
                ta = WebDriverWait(self.driver, 2).until(
                    EC.visibility_of_element_located(
                        (By.CSS_SELECTOR, letter_selector)
                    )
                )
                print("   DEBUG: Вакансия требует сопроводительное письмо")
            except TimeoutException:
                add_letter_buttons = self.driver.find_elements(
                    By.CSS_SELECTOR, '[data-qa="add-cover-letter"]'
                )
                add_letter_btn = next(
                    (
                        button for button in add_letter_buttons
                        if button.is_displayed() and button.is_enabled()
                    ),
                    None
                )
                if add_letter_btn:
                    print("   DEBUG: Нажимаем «Добавить сопроводительное»")
                    self._scroll_into_view(add_letter_btn)
                    add_letter_btn.click()

                    try:
                        ta = WebDriverWait(self.driver, 2).until(
                            EC.visibility_of_element_located(
                                (By.CSS_SELECTOR, letter_selector)
                            )
                        )
                        print("   DEBUG: Поле письма появилось и видимо")
                    except TimeoutException:
                        print("   DEBUG: Поле письма не появилось за 4 секунды")
                        ta = None
                else:
                    print("   DEBUG: Кнопка «Добавить сопроводительное» не найдена")
                    # Если вылезает тест/анкета — пропускаем вакансию
                    if self._has_test_instead_of_apply():
                        print("   DEBUG: обнаружен тест или анкета — пропускаем")
                        return False

            if ta:
                self._scroll_into_view(ta)
                ta.clear()
                ta.send_keys(letter_text)
            else:
                print("   DEBUG: Поле письма отсутствует. Проверяем, можно ли отправить отклик без него.")
            
            # --------------------------------------------------
            # 2. Ищем кнопку отправки отклика
            # --------------------------------------------------
            send_selector = (
                SEL.get("submit_apply")
                or '[data-qa="vacancy-response-submit-popup"]'
            )
            buttons = self.driver.find_elements(
                By.CSS_SELECTOR, send_selector
            )

            send = None
            for i, button in enumerate(buttons):
                if button.is_displayed():
                    send = button
                    break
            if send is None:
                print("   DEBUG: Видимая кнопка отправки не найдена")
                return False
            
            self._scroll_into_view(send)
            self._highlight(send)

            # --------------------------------------------------
            # 3. Нажимаем кнопку и собираем состояние страницы
            # --------------------------------------------------
            send.click()
            self.th.human_delay(1.0, 2.0)
            
            # Проверка на капчу
            captcha_selector = 'img[data-qa="account-captcha-picture"]'
            if any(element.is_displayed() for element in self.driver.find_elements(By.CSS_SELECTOR, captcha_selector)):
                print("\n   ВНИМАНИЕ: HH.ru требует пройти капчу!")
                input("   Реши капчу в открытом браузере, нажми Enter здесь...")

            try:
                # Ждём появления подтверждения успешного отклика
                WebDriverWait(self.driver, 1).until(
                    lambda driver: "Вы откликнулись" in (
                        driver.find_element(By.TAG_NAME, "body").text
                        .replace("\xa0", " ")
                    )
                )
                print("   DEBUG: Найдено подтверждение «Вы откликнулись»")
                return True

            except TimeoutException:
                print("   DEBUG: Подтверждение отклика не найдено")
                return False

        except TimeoutException:
            print("   DEBUG: TimeoutException при обработке отклика")
            return False

        except Exception as e:
            print(
                f"   DEBUG: ошибка при отправке отклика: "
                f"{type(e).__name__}: {e}"
            )
            return False


    def close(self):
        try:
            self.driver.quit()
        except Exception:
            pass


# ——————————————————— CLI ———————————————————
def now_in_working_hours() -> bool:
    start_h, end_h = WORKING_HOURS
    h = datetime.now().hour
    return start_h <= h <= end_h

def today_apply_count(sess: SessionLocal) -> int:
    d0 = datetime.combine(date.today(), datetime.min.time())
    d1 = datetime.combine(date.today(), datetime.max.time())
    return sess.query(ApplyLog).filter(
        ApplyLog.created_at >= d0,
        ApplyLog.created_at <= d1,
        ApplyLog.status == "success",
    ).count()

def log_apply(sess, url: str, title: str, rel: float, status: str, letter: str):
    row = ApplyLog(url=url, title=title[:500], relevance=rel, status=status, letter=letter or "")
    sess.add(row); sess.commit()

def matched_skills(title: str, body: str) -> Set[str]:
    text = (title + " " + body).lower()
    return {kw for kw in KEYWORDS if kw in text}

# ——— интерактивные хелперы ———
def _ask_bool(prompt: str, default: bool = False) -> bool:
    d = "Y/n" if default else "y/N"
    while True:
        ans = input(f"{prompt} ({d}): ").strip().lower()
        if ans == "": return default
        if ans in ("y","yes","д","да"): return True
        if ans in ("n","no","н","нет"): return False

def _ask_int(prompt: str, default: int, min_v: int = 1, max_v: int = 100) -> int:
    while True:
        ans = input(f"{prompt} [{default}]: ").strip()
        if ans == "": return default
        if ans.isdigit():
            v = int(ans)
            if min_v <= v <= max_v: return v

def _ask_float(prompt: str, default: float, min_v: float = 0.0, max_v: float = 1.0) -> float:
    while True:
        ans = input(f"{prompt} [{default}]: ").strip().replace(",", ".")
        if ans == "": return default
        try:
            v = float(ans)
            if min_v <= v <= max_v: return v
        except:
            pass

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="HH.ru parser & applier with limits/logs", add_help=True)
    ap.add_argument("--query", help="строка поиска (напр. 'Python Backend Developer')")
    ap.add_argument("--pages", type=int, help="сколько страниц пройти (1..10)")
    ap.add_argument("--auto-apply", action="store_true", help="включить автоотклик")
    ap.add_argument("--threshold", type=float, help="порог релевантности 0..1")
    ap.add_argument("--dry-run", action="store_true", help="не кликать, только симулировать отклики")
    args = ap.parse_args()

    # интерактив, если флаги не заданы
    if "--query" not in sys.argv:
        args.query = input("🔎 Что ищем? [по умолчанию: 'Python Backend Developer']: ").strip() or "Python Backend Developer"
    if "--pages" not in sys.argv:
        args.pages = _ask_int("Сколько страниц пройти", default=1, min_v=1, max_v=10)
    if "--threshold" not in sys.argv:
        args.threshold = _ask_float("Порог релевантности (0..1)", default=RELEVANCE_THRESHOLD, min_v=0.0, max_v=1.0)
    if "--auto-apply" not in sys.argv and "--dry-run" not in sys.argv:
        do_apply = _ask_bool("Включить автоотклик?", default=False)
        args.auto_apply = do_apply
        if do_apply:
            args.dry_run = _ask_bool("Сделать DRY-RUN (не отправлять, только симулировать)?", default=True)

    sess = SessionLocal()
    bot = HHParser()
    applied_cnt = 0

    try:
        # Авторизация (использует постоянный профиль, логин пригодится между запусками)
        bot.ensure_login()

        # Проверка на соответствие рабочим часам
        if not now_in_working_hours():
            print(f"⏸ Вне рабочих часов {WORKING_HOURS[0]:02d}:00–{WORKING_HOURS[1]:02d}:59 — отклики отключены.")
            args.auto_apply = False

        # Проверка на дневной лимит
        already = today_apply_count(sess)
        if already >= DAILY_APPLY_CAP:
            print(f"⏸ Дневной лимит ({DAILY_APPLY_CAP}) исчерпан. Сегодня уже {already} откликов.")
            args.auto_apply = False

        # поиск
        links = bot.search_links(args.query, pages=args.pages)
        print(f"🔎 Найдено ссылок: {len(links)}")

        for i, link in enumerate(links, 1):
            bot.driver.get(link)
            bot.th.human_delay(1.6, 3.1)

            if "captcha" in bot.driver.current_url.lower():
                print("⚠️ капча — стоп.")
                break

            title, body = bot.fetch_vacancy_text()
            rel = score_relevance(title, body)
            mskills = matched_skills(title, body)
            print(f"{i:02d}. rel={rel:.2f} — {link}")
            print(f"{title[:100]}")

            do_apply = args.auto_apply and rel >= args.threshold

            # Проверка на 'threshold'
            if not do_apply:
                print("   ❌ Пропуск (auto-apply отключён или 'threshold' ниже порога).")
                log_apply(sess, link, title, rel, "skip", "")
                continue

            # Проверка на дневной лимит «на лету»
            already = today_apply_count(sess)
            if already >= DAILY_APPLY_CAP:
                print(f"⏸ Достигли дневного лимита {DAILY_APPLY_CAP}, дальше не откликаемся.")
                log_apply(sess, link, title, rel, "skip", "")
                break

            letter = build_letter(mskills)
            if args.dry_run:
                print("   ⏩ DRY-RUN: письмо сгенерировано, отклик НЕ отправлен.")
                log_apply(sess, link, title, rel, "skip", letter)
            else:
                ok = bot.apply_with_letter(letter)
                if ok:
                    print(f"   ✅ Отклик отправлен. Уже {already} откликов за сегодня")
                    log_apply(sess, link, title, rel, "success", letter)
                    applied_cnt += 1

                    lo, hi = COOLDOWN_AFTER_APPLY
                    bot.th.human_delay(lo, hi)
                else:
                    print("   ⚠️ Отклик не подтверждён. В БД записываем неуспешную попытку.")
                    # input('Нажмите любую кнопку...')
                    log_apply(sess, link, title, rel, "skip", letter)
        print(f"\nГотово. Откликов отправлено: {applied_cnt}")
    finally:
        sess.close()
        bot.close()
