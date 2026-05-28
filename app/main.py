import os
from fastapi import FastAPI, Depends, Request, Form, HTTPException, BackgroundTasks
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
import json
import logging

from sqlalchemy import text
from app.config import settings
from app.database import engine, Base, get_db
from app.models import Geo, Issue, Angle, Feedback
from app.services.news_collector import collect_news
from app.services.llm_pipeline import run_full_pipeline

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Initialize FastAPI
app = FastAPI(title=settings.APP_NAME, version="1.0.0")

# Setup templates and static files
# Make sure static path exists
os.makedirs("app/static/css", exist_ok=True)
app.mount("/static", StaticFiles(directory="app/static"), name="static")

templates = Jinja2Templates(directory="app/templates")


# Initialize database tables on startup
@app.on_event("startup")
def startup_db_init():
    logger.info("Initializing database tables...")
    Base.metadata.create_all(bind=engine)

    # Dynamic migration to add search_queries if it does not exist
    db = next(get_db())
    try:
        db.execute(text("ALTER TABLE geos ADD COLUMN search_queries TEXT DEFAULT '[]'"))
        db.commit()
        logger.info("Successfully added search_queries column to geos table.")
    except Exception:
        pass  # Already exists

    # Seed default GEOs if database is empty
    try:
        if db.query(Geo).count() == 0:
            logger.info("Seeding default GEOs...")
            default_geos = [
                Geo(
                    country="Brazil",
                    language="pt",
                    rss_sources=json.dumps(
                        [
                            "https://news.google.com/rss/search?q=economia+when:7d&hl=pt-BR&gl=BR&ceid=BR:pt",
                            "https://news.google.com/rss/search?q=escandalo+when:7d&hl=pt-BR&gl=BR&ceid=BR:pt",
                        ]
                    ),
                    target_offers=json.dumps(
                        [
                            "Списание долгов (Limpa Nome)",
                            "Авиатор (Aviator)",
                            "Похудение (Keto)",
                        ]
                    ),
                ),
                Geo(
                    country="India",
                    language="en",
                    rss_sources=json.dumps(
                        [
                            "https://news.google.com/rss/search?q=finance+when:7d&hl=en-IN&gl=IN&ceid=IN:en"
                        ]
                    ),
                    target_offers=json.dumps(
                        [
                            "Заработок (Make Money)",
                            "Крипто-трейдинг",
                            "Финансовые займы",
                        ]
                    ),
                ),
                Geo(
                    country="Mexico",
                    language="es",
                    rss_sources=json.dumps([]),
                    target_offers=json.dumps(
                        ["Кредиты (Prestamos)", "Казино", "Средства от суставов"]
                    ),
                ),
            ]
            db.add_all(default_geos)
            db.commit()
            logger.info("Default GEOs seeded successfully.")
    except Exception as e:
        logger.error(f"Error seeding default database: {str(e)}")
    finally:
        db.close()


@app.on_event("startup")
async def start_telegram_bot():
    if settings.TELEGRAM_BOT_TOKEN:
        import asyncio
        from app.services.telegram_bot import TelegramBot

        bot = TelegramBot()
        asyncio.create_task(bot.start_polling())


# --- UI ROUTERS (Jinja2 Rendered Pages) ---


@app.get("/", response_class=HTMLResponse)
def index_page(request: Request, geo_id: int = None, db: Session = Depends(get_db)):
    geos = db.query(Geo).filter(Geo.is_active).all()
    active_geo = None
    active_geo_offers = []
    active_geo_rss = []
    active_geo_queries = []

    if geo_id:
        active_geo = db.query(Geo).filter(Geo.id == geo_id).first()
        if active_geo:
            try:
                active_geo_offers = json.loads(active_geo.target_offers)
                active_geo_rss = json.loads(active_geo.rss_sources)
                active_geo_queries = json.loads(active_geo.search_queries or "[]")
            except Exception:
                active_geo_offers = []
                active_geo_rss = []
                active_geo_queries = []

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "request": request,
            "geos": geos,
            "active_geo": active_geo,
            "active_geo_offers": active_geo_offers,
            "active_geo_rss": active_geo_rss,
            "active_geo_queries": active_geo_queries,
            "settings": settings,
        },
    )


@app.post("/geo")
def create_geo(
    country: str = Form(...),
    language: str = Form("ru"),
    target_offers: str = Form(""),
    db: Session = Depends(get_db),
):
    # Parse offers comma separated
    offers_list = [o.strip() for o in target_offers.split(",") if o.strip()]

    # Check if geo already exists
    existing = db.query(Geo).filter(Geo.country.ilike(country)).first()
    if existing:
        return RedirectResponse(url=f"/?geo_id={existing.id}", status_code=303)

    geo = Geo(
        country=country,
        language=language,
        rss_sources=json.dumps([]),
        target_offers=json.dumps(offers_list),
    )
    db.add(geo)
    db.commit()
    db.refresh(geo)
    return RedirectResponse(url=f"/?geo_id={geo.id}", status_code=303)


@app.post("/geo/{geo_id}/update")
def update_geo(
    geo_id: int,
    target_offers: str = Form(""),
    rss_sources: str = Form(""),
    search_queries: str = Form(""),
    db: Session = Depends(get_db),
):
    geo = db.query(Geo).filter(Geo.id == geo_id).first()
    if not geo:
        raise HTTPException(status_code=404, detail="GEO not found")

    offers_list = [o.strip() for o in target_offers.split(",") if o.strip()]
    rss_list = [r.strip() for r in rss_sources.split("\n") if r.strip()]
    queries_list = [q.strip() for q in search_queries.split("\n") if q.strip()]

    geo.target_offers = json.dumps(offers_list)
    geo.rss_sources = json.dumps(rss_list)
    geo.search_queries = json.dumps(queries_list)

    db.commit()
    return RedirectResponse(url=f"/?geo_id={geo.id}", status_code=303)


async def sync_and_notify_task(issue_id: int, app_base_url: str):
    from app.database import SessionLocal
    from app.models import Issue
    from app.services.airtable_sync import sync_issue_to_airtable
    from app.services.telegram_notifier import send_telegram_notification

    db = SessionLocal()
    try:
        issue = db.query(Issue).filter(Issue.id == issue_id).first()
        if not issue:
            logger.error(f"Issue #{issue_id} not found for background sync.")
            return

        logger.info(f"Starting background Airtable sync for Issue #{issue.id}...")
        airtable_url = await sync_issue_to_airtable(issue)

        logger.info(f"Sending telegram notification for Issue #{issue.id}...")
        await send_telegram_notification(
            issue, app_base_url=app_base_url, airtable_url=airtable_url
        )
    except Exception as e:
        logger.error(f"Error in sync_and_notify_task: {str(e)}")
    finally:
        db.close()


@app.post("/geo/{geo_id}/generate")
async def generate_issue(
    geo_id: int, background_tasks: BackgroundTasks, db: Session = Depends(get_db)
):
    geo = db.query(Geo).filter(Geo.id == geo_id).first()
    if not geo:
        raise HTTPException(status_code=404, detail="GEO not found")

    # 1. Parse lists
    try:
        rss_list = json.loads(geo.rss_sources)
    except Exception:
        rss_list = []

    try:
        queries_list = json.loads(geo.search_queries or "[]")
    except Exception:
        queries_list = []

    # 2. Collect news
    logger.info(f"Collecting news for {geo.country}...")
    raw_articles = await collect_news(
        geo.country,
        custom_rss_list=rss_list,
        search_queries=queries_list,
        language=geo.language,
        limit=20,
    )
    logger.info(f"Collected {len(raw_articles)} articles.")

    # 3. Run LLM pipeline
    issue = await run_full_pipeline(
        db, geo_id, responsible_lead="Lead UA Team", raw_articles=raw_articles
    )

    # 4. Trigger Airtable sync and Telegram notification in background
    app_url = os.getenv("APP_URL", f"http://{settings.APP_HOST}:{settings.APP_PORT}")
    background_tasks.add_task(sync_and_notify_task, issue.id, app_url)

    return RedirectResponse(url=f"/issue/{issue.id}", status_code=303)


@app.get("/issue/{issue_id}", response_class=HTMLResponse)
def issue_detail_page(request: Request, issue_id: int, db: Session = Depends(get_db)):
    issue = db.query(Issue).filter(Issue.id == issue_id).first()
    if not issue:
        raise HTTPException(status_code=404, detail="Issue not found")

    # Fetch and flat-map all angles with headlines
    angles = (
        db.query(Angle)
        .filter(Angle.info_reason_id.in_([ir.id for ir in issue.info_reasons]))
        .all()
    )
    feedbacks = (
        db.query(Feedback)
        .filter(Feedback.issue_id == issue.id)
        .order_by(Feedback.created_at.desc())
        .all()
    )

    # Retrieve past feedback for this GEO to display historical results
    past_issues = (
        db.query(Issue).filter(Issue.geo_id == issue.geo_id, Issue.id != issue.id).all()
    )
    past_feedback_summary = []
    if past_issues:
        past_ids = [p.id for p in past_issues]
        past_feedback_summary = (
            db.query(Feedback)
            .filter(Feedback.issue_id.in_(past_ids), Feedback.result == "converted")
            .order_by(Feedback.created_at.desc())
            .limit(5)
            .all()
        )

    return templates.TemplateResponse(
        request=request,
        name="issue_detail.html",
        context={
            "request": request,
            "issue": issue,
            "angles": angles,
            "feedbacks": feedbacks,
            "past_feedback_summary": past_feedback_summary,
            "settings": settings,
        },
    )


@app.post("/feedback")
def submit_feedback(
    issue_id: int = Form(...),
    angle_id: str = Form(...),
    result: str = Form(...),
    comment: str = Form(...),
    db: Session = Depends(get_db),
):
    actual_angle_id = None
    if angle_id and angle_id != "all":
        try:
            actual_angle_id = int(angle_id)
        except ValueError:
            pass

    fb = Feedback(
        issue_id=issue_id, angle_id=actual_angle_id, result=result, comment=comment
    )
    db.add(fb)
    db.commit()
    return RedirectResponse(url=f"/issue/{issue_id}#feedback", status_code=303)


# --- PROGRAMMATIC API ROUTERS (JSON) ---


@app.get("/api/geos")
def api_list_geos(db: Session = Depends(get_db)):
    geos = db.query(Geo).all()
    result = []
    for g in geos:
        result.append(
            {
                "id": g.id,
                "country": g.country,
                "language": g.language,
                "target_offers": json.loads(g.target_offers) if g.target_offers else [],
                "rss_sources": json.loads(g.rss_sources) if g.rss_sources else [],
            }
        )
    return result


@app.get("/api/issue/{issue_id}")
def api_get_issue(issue_id: int, db: Session = Depends(get_db)):
    issue = db.query(Issue).filter(Issue.id == issue_id).first()
    if not issue:
        raise HTTPException(status_code=404, detail="Issue not found")

    # Serialize issue with sub-objects manually to avoid recursion
    reasons = []
    for ir in issue.info_reasons:
        angles_list = []
        for a in ir.angles:
            headlines_list = []
            for h in a.headlines:
                headlines_list.append(
                    {
                        "id": h.id,
                        "text": h.text,
                        "format": h.format,
                        "char_length": h.char_length,
                    }
                )
            angles_list.append(
                {
                    "id": a.id,
                    "idea_number": a.idea_number,
                    "formulation": a.formulation,
                    "offer_connection": a.offer_connection,
                    "target_pain": a.target_pain,
                    "creative_type": a.creative_type,
                    "test_priority": a.test_priority,
                    "is_top5": a.is_top5,
                    "top5_reasoning": a.top5_reasoning,
                    "headlines": headlines_list,
                }
            )

        risks_list = []
        for r in ir.risks:
            risks_list.append(
                {
                    "id": r.id,
                    "legal_risk": r.legal_risk,
                    "platform_ban_risk": r.platform_ban_risk,
                    "audience_negative_risk": r.audience_negative_risk,
                    "reputation_risk": r.reputation_risk,
                    "expiry_note": r.expiry_note,
                }
            )

        reasons.append(
            {
                "id": ir.id,
                "title": ir.title,
                "source_url": ir.source_url,
                "source_type": ir.source_type,
                "news_date": str(ir.news_date) if ir.news_date else None,
                "category": ir.category,
                "description": ir.description,
                "emotional_trigger": ir.emotional_trigger,
                "urgency": ir.urgency,
                "relevance_score": ir.relevance_score,
                "angles": angles_list,
                "risks": risks_list,
            }
        )

    return {
        "id": issue.id,
        "geo": {
            "id": issue.geo.id,
            "country": issue.geo.country,
            "language": issue.geo.language,
        },
        "period_start": issue.period_start,
        "period_end": issue.period_end,
        "responsible_lead": issue.responsible_lead,
        "status": issue.status,
        "created_at": str(issue.created_at),
        "info_reasons": reasons,
    }
