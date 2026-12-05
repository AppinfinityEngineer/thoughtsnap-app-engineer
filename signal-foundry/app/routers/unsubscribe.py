from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db, utcnow
from app.models import EmailTest, Prospect
from app.routers.public import templates
from app.services.outreach.service import suppress

router = APIRouter()


@router.api_route("/unsubscribe/{token}", methods=["GET", "POST"])
def unsubscribe(token: str, request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    prospect = db.scalar(select(Prospect).where(Prospect.unsubscribe_token == token))
    if not prospect:
        test = db.scalar(select(EmailTest).where(EmailTest.unsubscribe_token == token))
        if not test:
            raise HTTPException(404, "Unsubscribe link not found")
        # Internal provider checks are not prospect subscriptions. Record the public route check.
        test.unsubscribe_checked_at = utcnow()
        db.commit()
        return templates.TemplateResponse(request, "public/unsubscribed.html", {})
    suppress(db, prospect.email, "UNSUBSCRIBED", prospect.company_name)
    return templates.TemplateResponse(request, "public/unsubscribed.html", {})
