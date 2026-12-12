from fastapi import FastAPI
from pydantic import BaseModel
from typing import List
from bot.parser import HHParser
from bot.relevance import score_relevance, MY_SKILLS
from bot.cover_letter import generate_letter
from db.database import engine, SessionLocal
from db.models import Base, ApplyLog

Base.metadata.create_all(bind=engine)
app = FastAPI(title="hh-auto-apply API")

class SearchRequest(BaseModel):
    query: str
    pages: int = 1
    auto_apply: bool = False

class SearchResponseItem(BaseModel):
    url: str
    title: str
    relevance: float
    applied: bool = False

@app.post("/search", response_model=List[SearchResponseItem])
def search(req: SearchRequest):
    bot = HHParser()
    sess = SessionLocal()
    results = []
    try:
        links = bot.search_links(req.query, pages=req.pages)
        for link in links:
            bot.driver.get(link)
            bot.th.human_delay(1.5, 3.0)
            if "captcha" in bot.driver.current_url.lower():
                break

            title, body = bot.fetch_vacancy_text()
            rel = score_relevance(title, body)
            applied = False

            if req.auto_apply and rel >= 0.35:
                # подбираем matched skills для письма
                text_all = (title + " " + body).lower()
                matched = sorted({kw for kw in MY_SKILLS if kw in text_all})
                letter = generate_letter(matched)
                applied = bot.apply_with_letter(letter)

                log = ApplyLog(url=link, title=title[:500], relevance=rel, status="success" if applied else "fail")
                sess.add(log); sess.commit()

            results.append(SearchResponseItem(url=link, title=title[:500], relevance=rel, applied=applied))
        return results
    finally:
        sess.close()
        bot.close()

@app.get("/logs")
def logs():
    sess = SessionLocal()
    try:
        rows = sess.query(ApplyLog).order_by(ApplyLog.id.desc()).limit(200).all()
        return [
            {
                "id": r.id,
                "url": r.url,
                "title": r.title,
                "relevance": r.relevance,
                "status": r.status,
                "created_at": r.created_at.isoformat() if r.created_at else None
            } for r in rows
        ]
    finally:
        sess.close()
