from bot.parser import HHParser
from bot.relevance import score_relevance
from bot.cover_letter import generate_letter
from bot.relevance import MY_SKILLS
if __name__ == "__main__":
    bot = HHParser()
    try:
        links = bot.search_links("Python разработчик", pages=1)
        print("Найдено:", len(links))
        for u in links[:10]:
            bot.driver.get(u)
            bot.th.human_delay(1.5, 3.0)
            title, body = bot.fetch_vacancy_text()
            rel = score_relevance(title, body)
            print(f"{rel:.2f} — {title} — {u}")
    finally:
        bot.close()
