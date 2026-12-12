import os
from pathlib import Path

from dotenv import load_dotenv

# .env лежит рядом с config.py и не попадает в git
load_dotenv(Path(__file__).with_name(".env"))

# — браузер/профиль —
EDGE_PROFILE_NAME = "Default"

# — удалённый режим через Selenium Grid (docker) —
REMOTE_WEBDRIVER_URL = os.getenv("REMOTE_WEBDRIVER_URL")
USE_REMOTE = bool(REMOTE_WEBDRIVER_URL)

# — поведение бота —
HUMAN_DELAY_RANGE = (1.2, 3.8)
DELAY_AFTER_LOGIN = (4.0, 6.0)
MAX_VACANCIES_PER_RUN = 1000
RELEVANCE_THRESHOLD = 0.1

# антиспам
DAILY_APPLY_CAP = 200              # максимум откликов в сутки
WORKING_HOURS = (10, 22)           # локальное время: с 10:00 до 22:59
COOLDOWN_AFTER_APPLY = (2.5, 5.5)  # пауза после отклика

# — данные для сопроводительных писем (из .env) —
APPLICANT_NAME = os.getenv("APPLICANT_NAME", "").strip()
APPLICANT_PHONE = os.getenv("APPLICANT_PHONE", "").strip()
APPLICANT_TELEGRAM = os.getenv("APPLICANT_TELEGRAM", "").strip()
APPLICANT_EMAIL = os.getenv("APPLICANT_EMAIL", "").strip()


def _build_signature() -> str:
    lines = ["С уважением,"]
    if APPLICANT_NAME:
        lines.append(APPLICANT_NAME)

    contacts = []
    if APPLICANT_PHONE:
        contacts.append(f"Тел.: {APPLICANT_PHONE}")
    if APPLICANT_TELEGRAM:
        contacts.append(f"Telegram: {APPLICANT_TELEGRAM}")
    if APPLICANT_EMAIL:
        contacts.append(f"Email: {APPLICANT_EMAIL}")
    if contacts:
        lines.append("\n".join(contacts))

    return "\n".join(lines)


DEFAULT_COVER_SIGNATURE = _build_signature()

# — селекторы hh.ru —
SEL = {
    "search_input": "#a11y-search-input",
    "serp_title_links": 'a[data-qa="serp-item__title"]',
    "apply_btn": '[data-qa="vacancy-response-link-top"]',
    "letter_textarea": 'textarea[data-qa="vacancy-response-popup-form-letter-input"]',
    "submit_apply": '[data-qa="vacancy-response-submit-popup"]',
    "login_link": 'a[data-qa="login"]',
    "vacancy_description": '[data-qa="vacancy-description"]',
}

DB_URL = "sqlite:///./hh_logs.db"

PERSISTENT_PROFILE_DIR = str(Path(__file__).parent / ".edge_profile_persistent")