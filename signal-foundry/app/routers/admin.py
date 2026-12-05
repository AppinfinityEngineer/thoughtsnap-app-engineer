import csv
import io
import secrets
from decimal import Decimal

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.config import get_settings
from app.database import get_db, utcnow
from app.models import (
    Campaign,
    Customer,
    JobRun,
    Lead,
    Match,
    OutreachMessage,
    Prospect,
    Suppression,
    Tender,
    Vertical,
)
from app.routers.public import templates
from app.schemas import CustomerInput
from app.security import check_csrf, csrf_token, require_admin, throttle
from app.services.companies_house.verification import verify
from app.services.email.digest import digest_matches, render_digest
from app.services.matching.engine import run_matching
from app.services.outreach.service import (
    approve,
    create_campaign,
    eligible,
    import_csv,
    manual_verify,
    send_campaign,
    suppress,
)
from app.services.procurement.ingestion import ingest

login_router = APIRouter(prefix="/admin")
router = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)])


@login_router.get("/login")
def login_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "admin/login.html",
        {"csrf": csrf_token(request), "configured": bool(get_settings().admin_password)},
    )


@login_router.post("/login")
def login(
    request: Request, username: str = Form(), password: str = Form(), csrf: str = Form("")
) -> Response:
    check_csrf(request, csrf)
    throttle("login:" + (request.client.host if request.client else "unknown"), 10)
    settings = get_settings()
    good_user = secrets.compare_digest(username.encode(), settings.admin_username.encode())
    good_password = bool(settings.admin_password) and secrets.compare_digest(
        password.encode(), settings.admin_password.encode()
    )
    if not (good_user and good_password):
        return templates.TemplateResponse(
            request,
            "admin/login.html",
            {
                "csrf": csrf_token(request),
                "configured": bool(settings.admin_password),
                "error": "Invalid login",
            },
            status_code=401,
        )
    request.session.clear()
    request.session["admin"] = True
    csrf_token(request)
    return RedirectResponse("/admin", status_code=303)


@router.post("/logout")
def logout(request: Request, csrf: str = Form("")) -> RedirectResponse:
    check_csrf(request, csrf)
    request.session.clear()
    return RedirectResponse("/admin/login", status_code=303)


@router.get("")
def dashboard(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    def count(model, *clauses) -> int:
        return db.scalar(select(func.count()).select_from(model).where(*clauses)) or 0

    today = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    stats = {
        "Tenders ingested": count(Tender),
        "Open notices": count(Tender, Tender.status == "OPEN", Tender.deadline_at > utcnow()),
        "Cleaning matches ≥75": count(Match, Match.score >= 75, Match.actionable.is_(True)),
        "Customers": count(Customer),
        "Eligible prospects": sum(
            eligible(db, p, get_settings())[0] for p in db.scalars(select(Prospect))
        ),
        "Emails sent today (UTC)": count(OutreachMessage, OutreachMessage.sent_at >= today)
        + (
            db.scalar(
                select(func.sum(JobRun.emails_sent)).where(
                    JobRun.job_name == "daily_digest", JobRun.started_at >= today
                )
            )
            or 0
        ),
        "Suppressed addresses": count(Suppression),
    }
    return templates.TemplateResponse(
        request,
        "admin/dashboard.html",
        {
            "csrf": csrf_token(request),
            "stats": stats,
            "last_run": db.scalar(
                select(JobRun).where(JobRun.job_name == "ingest").order_by(JobRun.id.desc())
            ),
            "leads": db.scalars(select(Lead).order_by(Lead.id.desc()).limit(30)).all(),
            "settings": get_settings(),
        },
    )


SECTIONS = {
    "tenders": Tender,
    "matches": Match,
    "customers": Customer,
    "prospects": Prospect,
    "campaigns": Campaign,
    "suppression": Suppression,
    "runs": JobRun,
}


@router.get("/customers/new")
@router.get("/customers/{customer_id}/edit")
def customer_form(
    request: Request, customer_id: int | None = None, db: Session = Depends(get_db)
) -> HTMLResponse:
    customer = db.get(Customer, customer_id) if customer_id else None
    if customer_id and not customer:
        raise HTTPException(404)
    return templates.TemplateResponse(
        request,
        "admin/customer.html",
        {
            "csrf": csrf_token(request),
            "customer": customer,
            "verticals": db.scalars(select(Vertical)).all(),
            "settings": get_settings(),
        },
    )


@router.get("/customers/{customer_id}/digest", response_class=HTMLResponse)
def preview_digest(customer_id: int, db: Session = Depends(get_db)) -> HTMLResponse:
    customer = db.get(Customer, customer_id)
    if not customer:
        raise HTTPException(404)
    matches = digest_matches(db, customer, get_settings())
    return HTMLResponse(render_digest(customer, matches).html)


@router.get("/tenders/{tender_id}")
def tender_detail(tender_id: int, request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    tender = db.get(Tender, tender_id)
    if not tender:
        raise HTTPException(404)
    return templates.TemplateResponse(
        request, "admin/tender.html", {"csrf": csrf_token(request), "tender": tender}
    )


@router.get("/campaigns/{campaign_id}")
def campaign_detail(
    campaign_id: int, request: Request, db: Session = Depends(get_db)
) -> HTMLResponse:
    campaign = db.get(Campaign, campaign_id)
    if not campaign:
        raise HTTPException(404)
    rows = db.scalars(
        select(OutreachMessage)
        .where(OutreachMessage.campaign_id == campaign_id)
        .order_by(OutreachMessage.id)
    ).all()
    return templates.TemplateResponse(
        request,
        "admin/campaign.html",
        {
            "csrf": csrf_token(request),
            "campaign": campaign,
            "rows": rows,
            "settings": get_settings(),
        },
    )


@router.get("/verticals")
def verticals(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "admin/verticals.html",
        {"csrf": csrf_token(request), "verticals": db.scalars(select(Vertical)).all()},
    )


@router.get("/{section}")
def listing(
    section: str, request: Request, page: int = 1, q: str = "", db: Session = Depends(get_db)
) -> HTMLResponse:
    if section not in SECTIONS:
        raise HTTPException(404)
    model = SECTIONS[section]
    page = max(1, page)
    query = select(model)
    if q and section == "tenders":
        query = query.where(Tender.title.ilike(f"%{q[:200]}%"))
    if section == "matches":
        query = query.where(Match.actionable.is_(True)).order_by(Match.score.desc())
    rows = db.scalars(query.order_by(model.id.desc()).offset((page - 1) * 50).limit(51)).all()
    return templates.TemplateResponse(
        request,
        "admin/list.html",
        {
            "csrf": csrf_token(request),
            "section": section,
            "rows": rows[:50],
            "page": page,
            "has_next": len(rows) > 50,
            "q": q,
            "settings": get_settings(),
        },
    )


def csv_list(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def perform_action(action: str, form: dict, db: Session) -> str:
    settings = get_settings()
    if action == "ingest":
        ingest(db, settings)
        return "/admin/runs"
    if action == "match":
        run_matching(db, settings)
        return "/admin/matches"
    if action == "save-customer":
        data = {
            key: form.get(key, "") for key in ("company_name", "email", "contact_name", "vertical")
        }
        for key in ("regions", "nuts_codes", "include_keywords", "exclude_keywords", "cpv_codes"):
            data[key] = csv_list(form.get(key, ""))
        for key in ("active", "digest_enabled", "founding_customer"):
            data[key] = key in form
        for key in ("minimum_value", "maximum_value"):
            data[key] = Decimal(form[key]) if form.get(key) else None
        for key in ("minimum_match_score", "digest_hour", "monthly_price"):
            data[key] = form.get(key)
        validated = CustomerInput(**data)
        if not db.get(Vertical, validated.vertical):
            raise ValueError("Unknown vertical")
        customer = db.get(Customer, int(form["id"])) if form.get("id") else Customer()
        if customer is None:
            raise ValueError("Customer not found")
        for key, value in validated.model_dump().items():
            setattr(customer, key, value)
        db.add(customer)
        db.commit()
        return "/admin/customers"
    if action == "save-vertical":
        vertical = db.get(Vertical, form["key"])
        if not vertical:
            vertical = Vertical(key=form["key"].strip(), name=form["name"].strip())
            db.add(vertical)
        vertical.name = form["name"].strip()
        for key in ("cpv_codes", "positive_phrases", "excluded_keywords"):
            setattr(vertical, key, csv_list(form.get(key, "")))
        db.commit()
        return "/admin/verticals"
    if action in {"add-prospect", "import-prospects"}:
        if action == "import-prospects":
            content = form["csv_content"]
        else:
            buffer = io.StringIO()
            fields = [
                "company_name",
                "company_number",
                "website",
                "email",
                "region",
                "source_url",
                "notes",
            ]
            writer = csv.DictWriter(buffer, fieldnames=fields)
            writer.writeheader()
            writer.writerow({k: form.get(k, "") for k in fields})
            content = buffer.getvalue()
        import_csv(db, content, settings)
        return "/admin/prospects"
    if action in {"verify-prospect", "approve-prospect"}:
        prospect = db.get(Prospect, int(form["id"]))
        if not prospect:
            raise ValueError("Prospect not found")
        if action == "verify-prospect":
            verify(db, prospect, settings)
        else:
            manual_verify(db, prospect, form["company_type"], form["evidence"], settings)
        return "/admin/prospects"
    if action == "suppress":
        from pydantic import EmailStr, TypeAdapter

        email = str(TypeAdapter(EmailStr).validate_python(form["email"]))
        suppress(db, email, form.get("reason", "MANUAL"))
        return "/admin/suppression"
    if action == "create-campaign":
        campaign = create_campaign(db, form.get("name", ""), settings)
        return f"/admin/campaigns/{campaign.id}"
    if action == "approve-message":
        row = db.get(OutreachMessage, int(form["id"]))
        if not row:
            raise ValueError("Message not found")
        approve(db, row, settings)
        return f"/admin/campaigns/{row.campaign_id}"
    if action == "send-campaign":
        campaign = db.get(Campaign, int(form["id"]))
        if not campaign:
            raise ValueError("Campaign not found")
        send_campaign(db, campaign.id, settings)
        return f"/admin/campaigns/{campaign.id}"
    raise ValueError("Unknown action")


@router.post("/actions/{action}")
async def actions(action: str, request: Request, db: Session = Depends(get_db)) -> Response:
    raw = await request.form(max_part_size=2_000_000)
    form = dict(raw)
    check_csrf(request, str(form.get("csrf", "")))
    if action == "import-prospects":
        upload = form.get("file")
        if upload and hasattr(upload, "read"):
            content = await upload.read(2_000_001)
            if len(content) > 2_000_000:
                raise HTTPException(413, "CSV too large")
            form["csv_content"] = content.decode("utf-8-sig")
    try:
        destination = await run_in_threadpool(perform_action, action, form, db)
    except (ValueError, KeyError, ArithmeticError) as exc:
        db.rollback()
        return templates.TemplateResponse(
            request,
            "admin/error.html",
            {"error": str(exc), "csrf": csrf_token(request)},
            status_code=400,
        )
    except Exception:
        db.rollback()
        return templates.TemplateResponse(
            request,
            "admin/error.html",
            {
                "error": "Action failed. Check duplicate emails and required fields, then review Runs.",
                "csrf": csrf_token(request),
            },
            status_code=400,
        )
    return RedirectResponse(destination, status_code=303)
