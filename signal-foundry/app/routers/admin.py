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
    EmailTest,
    JobRun,
    Lead,
    Match,
    Opportunity,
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
from app.services.email.readiness import missing_configuration, run_internal_test, test_passed
from app.services.free_matches import approve_free, create_trial, preview_free, send_free
from app.services.matching.engine import run_matching
from app.services.matching.preferences import CATEGORIES
from app.services.outreach.proof import match_prospect
from app.services.outreach.service import (
    approve,
    campaign_summary,
    create_campaign,
    eligible,
    import_csv,
    manual_verify,
    refresh_campaign,
    send_campaign,
    suppress,
)
from app.services.procurement.canonical import sync_opportunities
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
        "Unique actionable cleaning opportunities": db.scalar(
            select(func.count(func.distinct(Match.opportunity_id)))
            .join(Opportunity)
            .where(
                Match.actionable.is_(True),
                Match.score >= get_settings().match_threshold,
                Opportunity.active.is_(True),
                Opportunity.status.in_(["OPEN", "FUTURE"]),
                Opportunity.deadline_at > utcnow(),
            )
        )
        or 0,
        "Customer matches ≥ threshold": db.scalar(
            select(func.count(Match.id))
            .join(Customer)
            .join(Opportunity)
            .where(
                Match.actionable.is_(True),
                Match.score >= Customer.minimum_match_score,
                Customer.active.is_(True),
                Opportunity.active.is_(True),
                Opportunity.status.in_(["OPEN", "FUTURE"]),
                Opportunity.deadline_at > utcnow(),
            )
        )
        or 0,
        "Customers with new matches": sum(
            bool(digest_matches(db, c, get_settings(), trial=c.trial))
            for c in db.scalars(select(Customer).where(Customer.active.is_(True)))
        ),
        "Customers": count(Customer),
        "Eligible prospects": sum(
            eligible(db, p, get_settings())[0] for p in db.scalars(select(Prospect))
        ),
        "Emails sent today (UTC)": count(OutreachMessage, OutreachMessage.sent_at >= today)
        + count(Lead, Lead.free_sent_at >= today, Lead.free_status == "SENT")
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
            "email_ready": test_passed(db, get_settings()),
            "missing_configuration": missing_configuration(get_settings()),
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
    "leads": Lead,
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
            "categories": CATEGORIES,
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
            "summary": campaign_summary(db, campaign_id, get_settings()),
            "email_ready": test_passed(db, get_settings()),
            "missing_configuration": missing_configuration(get_settings()),
            "last_test": db.scalar(select(EmailTest).order_by(EmailTest.id.desc())),
        },
    )


@router.get("/verticals")
def verticals(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "admin/verticals.html",
        {"csrf": csrf_token(request), "verticals": db.scalars(select(Vertical)).all()},
    )


@router.get("/leads/{lead_id}")
def free_match_detail(lead_id: int, request: Request, db: Session = Depends(get_db)):
    lead = db.get(Lead, lead_id)
    if not lead:
        raise HTTPException(404)
    matches, message, fingerprint = preview_free(db, lead, get_settings())
    return templates.TemplateResponse(
        request,
        "admin/free_matches.html",
        {
            "csrf": csrf_token(request),
            "lead": lead,
            "matches": matches,
            "message": message,
            "fingerprint": fingerprint,
            "settings": get_settings(),
        },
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
        query = (
            query.join(Customer)
            .join(Opportunity)
            .where(
                Match.actionable.is_(True),
                Match.score >= Customer.minimum_match_score,
                Customer.active.is_(True),
                Opportunity.active.is_(True),
                Opportunity.status.in_(["OPEN", "FUTURE"]),
                Opportunity.deadline_at > utcnow(),
            )
            .order_by(Match.score.desc())
        )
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
            "categories": CATEGORIES,
            "eligibility": {p.id: eligible(db, p, get_settings()) for p in rows}
            if section == "prospects"
            else {},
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
        for key in (
            "regions",
            "nuts_codes",
            "include_keywords",
            "exclude_keywords",
            "cpv_codes",
            "coverage_postcode_areas",
            "service_categories",
        ):
            data[key] = csv_list(form.get(key, ""))
        data["digest_frequency"] = form.get("digest_frequency", "daily")
        for key in ("active", "digest_enabled", "founding_customer", "trial"):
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
                "coverage_regions",
                "source_url",
                "service_categories",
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
        campaign = create_campaign(
            db, form.get("name", ""), settings, form.get("template", "proof_first")
        )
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
    if action == "refresh-campaign":
        campaign = db.get(Campaign, int(form["id"]))
        if not campaign:
            raise ValueError("Campaign not found")
        refresh_campaign(db, campaign, settings)
        return f"/admin/campaigns/{campaign.id}"
    if action == "approve-selected":
        campaign_id = int(form["campaign_id"])
        for message_id in form.get("message_ids", []):
            row = db.get(OutreachMessage, int(message_id))
            if row and row.campaign_id == campaign_id:
                approve(db, row, settings)
        return f"/admin/campaigns/{campaign_id}"
    if action == "test-email":
        run_internal_test(db, settings)
        return f"/admin/campaigns/{int(form['id'])}"
    if action in {"create-trial", "approve-free", "send-free"}:
        lead = db.get(Lead, int(form["id"]))
        if not lead:
            raise ValueError("Request not found")
        if action == "create-trial":
            create_trial(db, lead, settings)
        elif action == "approve-free":
            approve_free(db, lead, settings, form.get("fingerprint", ""))
        else:
            send_free(db, lead, settings)
        return f"/admin/leads/{lead.id}"
    if action in {"save-prospect-profile", "match-prospect"}:
        prospect = db.get(Prospect, int(form["id"]))
        if not prospect:
            raise ValueError("Prospect not found")
        if action == "save-prospect-profile":
            from app.schemas import categories

            prospect.coverage_regions = csv_list(form.get("coverage_regions", ""))
            prospect.coverage_postcode_areas = csv_list(form.get("coverage_postcode_areas", ""))
            prospect.coverage_notes = form.get("coverage_notes", "")[:4000]
            prospect.service_categories = categories(form.get("service_categories", ""))
            prospect.manual_approved = False
        match_prospect(db, prospect, settings, sync_opportunities(db))
        prospect.outreach_eligible = eligible(db, prospect, settings)[0]
        db.commit()
        return "/admin/prospects"
    raise ValueError("Unknown action")


@router.post("/actions/{action}")
async def actions(action: str, request: Request, db: Session = Depends(get_db)) -> Response:
    raw = await request.form(max_part_size=2_000_000)
    form = dict(raw)
    form["message_ids"] = raw.getlist("message_ids")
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
