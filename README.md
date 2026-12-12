
---

# hh-auto-apply — автопоиск и автоотклики на hh.ru (Selenium + Edge)

Мини-сервис, который:

* ищет вакансии по запросу,
* оценивает релевантность по ключевым навыкам,
* при необходимости **автоматически откликается** с сопроводительным письмом,
* **не просит логин каждый раз** — использует постоянный профиль браузера,
* ведёт логи в SQLite, учитывает «рабочие часы» и дневной лимит.

> ⚠️ Используйте аккуратно. Соблюдайте правила hh.ru и не спамьте — бот имитирует «человеческие» задержки, но всё равно вы действуете на свой страх и риск.

---

## 1) Требования

* Windows 10/11 (проверялось на Win10 22H2)
* Python 3.10+ (желательно 3.11/3.12)
* Microsoft Edge (актуальная стабильная)
* `pip install -r requirements.txt`

> Если Edge не установлен — поставьте с официального сайта.
> Если драйвер не найдётся — проект сам скачает `msedgedriver` через `webdriver-manager`.

---

## 2) Установка

```bash
git clone <repo>
cd hh-auto-apply
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env   # затем заполните APPLICANT_* своими данными
```

### 2.1) Драйвер Edge — обновить перед запуском

`bot/msedgedriver.exe` должен совпадать по мажорной версии с установленным Edge.
После обновления Edge старый драйвер перестаёт работать, и запуск падает с ошибкой:

```
SessionNotCreatedException: This version of Microsoft Edge WebDriver only supports Microsoft Edge version 155
Current browser version is 159.0.4402.55
```

Проверка версий:

```powershell
# версия Edge: откройте edge://version в браузере
& "bot\msedgedriver.exe" --version
```

Обновление драйвера:

1. Узнайте мажорную версию Edge, например `159`.
2. Получите точную версию драйвера (подставьте свою мажорную версию):

   ```powershell
   curl.exe -sS "https://msedgedriver.microsoft.com/LATEST_RELEASE_159_WINDOWS"
   ```

3. Скачайте архив с драйвером (подставьте версию из шага 2):

   ```powershell
   curl.exe -L -o "$env:TEMP\edgedriver_win64.zip" "https://msedgedriver.microsoft.com/159.0.4402.55/edgedriver_win64.zip"
   Expand-Archive "$env:TEMP\edgedriver_win64.zip" "$env:TEMP\edgedriver" -Force
   Copy-Item "$env:TEMP\edgedriver\msedgedriver.exe" "bot\msedgedriver.exe" -Force
   ```

4. Проверьте, что версия совпала:

   ```powershell
   & "bot\msedgedriver.exe" --version
   ```

5. Запускайте бота.

> `bot/msedgedriver.exe` находится в `.gitignore` и не попадает в репозиторий.
> Если локального драйвера нет, код попробует скачать его через `webdriver-manager`.
> Если домен `msedgedriver.azureedge.net` недоступен, используйте ссылку `msedgedriver.microsoft.com` из шага 2.

---

## 3) Структура

```
.
├─ bot/
│  ├─ parser.py          # Selenium + логика поиска и откликов
│  ├─ relevance.py       # скоринг релевантности для API
│  ├─ cover_letter.py    # шаблон сопроводительного для API
│  └─ throttle.py        # "человеческие" задержки
├─ db/
│  ├─ database.py        # подключение к SQLite
│  └─ models.py          # модели SQLAlchemy (логи)
├─ devops/               # Dockerfile и docker-compose для Selenium Grid
├─ main.py               # FastAPI-сервис: POST /search, GET /logs
├─ config.py             # настройки проекта (без персональных данных)
├─ .env.example          # пример локальных настроек (скопировать в .env)
├─ requirements.txt
└─ README.md
```

> Локальные данные (`.env`, `hh_logs.db`, профиль Edge, `__pycache__`) перечислены в `.gitignore` и в репозиторий не попадают.

---

## 4) Настройки (`config.py` и `.env`)

Персональные данные для сопроводительных писем хранятся в `.env` (файл в `.gitignore`):

```bash
cp .env.example .env
```

Заполните:

```dotenv
APPLICANT_NAME=Иван Иванов
APPLICANT_PHONE=+7 (900) 000-00-00
APPLICANT_TELEGRAM=@username
APPLICANT_EMAIL=you@example.com
```

`config.py` читает эти переменные через `python-dotenv` и собирает подпись.
Если `.env` нет, проект запускается, но письма будут без контактов.

Остальные настройки — в `config.py`:

```python
from pathlib import Path

# Браузер/профиль
PERSISTENT_PROFILE_DIR = str(Path(__file__).parent / ".edge_profile_persistent")  # постоянный профиль Edge
# первый запуск спросит логин; далее сессия сохранится здесь

# Работа бота
HUMAN_DELAY_RANGE = (1.2, 3.8)     # случайные паузы между действиями
DELAY_AFTER_LOGIN = (4.0, 6.0)     # пауза после логина
MAX_VACANCIES_PER_RUN = 1000
RELEVANCE_THRESHOLD = 0.1
DAILY_APPLY_CAP = 200              # максимум откликов в сутки
WORKING_HOURS = (10, 22)           # 10:00–22:59
COOLDOWN_AFTER_APPLY = (2.5, 5.5)  # пауза после отклика

# Логи (SQLite)
DB_URL = "sqlite:///./hh_logs.db"

# Селекторы hh.ru (по умолчанию работают)
SEL = {
    "search_input": "#a11y-search-input",
    "serp_title_links": 'a[data-qa="serp-item__title"]',
    "apply_btn": '[data-qa="vacancy-response-link-top"]',
    "letter_textarea": 'textarea[data-qa="vacancy-response-popup-form-letter-input"]',
    "submit_apply": '[data-qa="vacancy-response-submit-popup"]',
    "login_link": 'a[data-qa="login"]',
    "vacancy_description": '[data-qa="vacancy-description"]',
}

# Опционально: удалённый запуск через Selenium Grid
USE_REMOTE = False
REMOTE_WEBDRIVER_URL = None
```

> Постоянный профиль `PERSISTENT_PROFILE_DIR` — ключ к тому, чтобы **не логиниться каждый раз**.
> При первом запуске зайдите в hh.ru — куки сохранятся в этот профиль.

---

## 5) Первый запуск (фиксируем логин)

```bash
python -m bot.parser
```

Скрипт откроет Edge с **постоянным профилем**:

1. Если увидите «🔑 Не авторизован...» — залогиньтесь на hh.ru в этом окне.
2. Вернитесь в консоль и нажмите Enter.
3. Дальше профиль сохранит сессию → будущие запуски **без входа**.

---

## 6) Режимы запуска

Интерактив (если флаги не указаны — спросит):

```bash
python -m bot.parser
```

С флагами:

```bash
# только посмотреть релевантность, без откликов
python -m bot.parser --query "Python разработчик" --pages 1

# прогнать с автооткликами (осторожно!)
python -m bot.parser --query "Python backend" --pages 1 --auto-apply

# «сухой» прогон (письма генерятся, но клик не делается)
python -m bot.parser --query "Python" --pages 2 --auto-apply --dry-run

# смягчить порог релевантности
python -m bot.parser --query "Python" --pages 2 --auto-apply --threshold 0.3
```

Лимиты и «рабочие часы» применяются автоматически:

* вне интервала `WORKING_HOURS` автоотклик отключается;
* при достижении `DAILY_APPLY_CAP` новые отклики не отправляются.

---

## 7) Как бот решает, откликаться ли

1. Собирает ссылки с выдачи (`MAX_VACANCIES_PER_RUN`, `--pages`).
2. Открывает вакансию, вытягивает title + описание.
3. Считает **релевантность** по набору ключевых слов (в заголовке — повышенный вес).
4. Если `rel >= threshold` → формирует сопроводительное письмо.
5. Ищет кнопку «Откликнуться».

   * Если вместо неё **тест/анкета** — **скип**.
   * Если поле письма обязательно — подставляет текст и отправляет.
6. Логирует результат в SQLite.

---

## 8) Логи (SQLite)

Файл БД: `hh_logs.db`. Таблица `apply_log` хранит:

* `url`, `title`, `relevance`, `status` (`success/fail/skip`), `letter`, `created_at`.

Быстрый просмотр (через Python):

```python
import sqlite3
conn = sqlite3.connect("hh_logs.db")
print(conn.execute("select id, created_at, status, relevance, url from apply_log order by id desc limit 20").fetchall())
```

---

## 9) Полезные сценарии

* **Сбросить сессию** (начать вход заново):
  остановите все процессы бота, удалите папку `./.edge_profile_persistent/` и запустите снова — залогиньтесь один раз.

* **Видите капчу часто?**
  уменьшите скорость (`HUMAN_DELAY_RANGE`), добавьте паузы между страницами, снизьте `MAX_VACANCIES_PER_RUN`.
  Слишком частые открытия и клики выглядят подозрительно.

* **Кнопки/селекторы изменились на hh.ru**:
  обновите блок `SEL` в `config.py` или список `APPLY_SELECTORS` в `parser.py`.

* **Надо пропускать конкретные компании/ключевые слова**:
  легко добавить фильтры в `search_links()` или перед `apply_with_letter()`.

---

## 10) Частые проблемы

* **Каждый запуск просит вход**
  → Убедитесь, что используется **одна и та же** папка `PERSISTENT_PROFILE_DIR`.
  → Не запускайте параллельно два экземпляра с этим же профилем.

* **DevToolsActivePort / crashed / profile in use**
  → Закройте все окна Edge перед запуском.
  → Не указывайте одновременно `--user-data-dir` в другом процессе.

* **`SessionNotCreatedException` / `NoSuchDriverException` / драйвер не находит Edge**
  → Проверьте, что мажорная версия `bot/msedgedriver.exe` совпадает с версией Edge (`edge://version`).
  → Инструкция по обновлению — в разделе «2.1) Драйвер Edge».

* **Капча**
  → Бот остановится; перезапустите позже, снизьте активность, варьируйте запросы.

---

## 11) Опционально: запуск через Selenium Grid (docker)

Если хотите гонять браузер в контейнерах:

1. Поднимите Selenium Grid + Edge Node (см. `devops/docker-compose.yml` — пример можно добавить позже).
2. В `config.py`:

   ```python
   USE_REMOTE = True
   REMOTE_WEBDRIVER_URL = "http://localhost:4444/wd/hub"
   ```
3. Запускайте как обычно. Профиль «на диск» в удалённом режиме не поддержан — тогда логин лучше хранить через куки/сохранение состояния (отдельная настройка).

---

## 12) Юридические и этические заметки

* Уважайте правила hh.ru: не отправляйте массово нерелевантные отклики.
* Держите «человеческие» задержки и дневные лимиты — так вы снижаете риск блокировки и не раздражаете работодателей.
* Сопроводительные письма лучше адаптировать под тип вакансии — шаблон можно расширить.

---

## 13) Roadmap / идеи на будущее

* Шаблоны сопроводительных под разные стеки (Django/FastAPI/ML/DevOps).
* Чёрный/белый список компаний и ключевых слов.
* Экспорт логов в CSV/Excel.
* Телеграм-уведомления о новых откликах.
* Docker-образ с headless-режимом и VNC.
* Семплинг выдачи по времени (не только первые страницы).

---

### Быстрый старт (tl;dr)

```bash
# 1) установка
.venv\Scripts\activate
pip install -r requirements.txt

# 2) первый запуск → один раз войти в hh.ru
python -m bot.parser

# 3) автоотклики (в рабочие часы, с лимитами)
python -m bot.parser --query "Python разработчик" --pages 1 --auto-apply
```
