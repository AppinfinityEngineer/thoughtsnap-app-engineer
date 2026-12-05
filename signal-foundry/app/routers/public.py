from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import ROOT, get_settings
from app.database import get_db
from app.models import Lead
from app.schemas import LeadInput, normal_email
from app.security import check_csrf, csrf_token, throttle
from app.services.email.provider import Message, deliver

router = APIRouter()
templates = Jinja2Templates(directory=ROOT / "app" / "templates")


@router.get("/", response_class=HTMLResponse)
def home(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "public/index.html", {"csrf": csrf_token(request)})


@router.get("/privacy", response_class=HTMLResponse)
def privacy(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "public/privacy.html", {})


@router.post("/leads", response_class=HTMLResponse)
def lead(
    request: Request,
    company_name: str = Form(),
    email: str = Form(),
    areas_covered: str = Form(),
    website: str = Form(""),
    csrf: str = Form(""),
    contact_time: str = Form(""),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    check_csrf(request, csrf)
    throttle("lead:" + (request.client.host if request.client else "unknown"), 10)
    if contact_time:
        return templates.TemplateResponse(request, "public/thanks.html", {})
    try:
        data = LeadInput(
            company_name=company_name, email=email, areas_covered=areas_covered, website=website
        )
    except ValidationError:
        return templates.TemplateResponse(
            request,
            "public/index.html",
            {
                "csrf": csrf_token(request),
                "error": "Please enter a company name, valid email and areas covered.",
            },
            status_code=422,
        )
    address = normal_email(data.email)
    existing = db.scalar(select(Lead).where(Lead.email == address))
    if not existing:
        db.add(Lead(**{**data.model_dump(), "email": address}))
        db.commit()
        settings = get_settings()
        if settings.admin_notification_email:
            try:
                deliver(
                    Message(
                        settings.admin_notification_email,
                        "New TenderSignal free-match request",
                        f"Company: {data.company_name}\nEmail: {address}\nAreas: {data.areas_covered}\nWebsite: {data.website}",
                    ),
                    settings,
                    "notification",
                )
            except Exception:
                # Lead is durable even if notification fails; visible in admin dashboard.
                import logging

                logging.getLogger(__name__).warning("Lead saved; admin notification failed")
    return templates.TemplateResponse(request, "public/thanks.html", {})
