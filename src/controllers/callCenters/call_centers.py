import csv
import hashlib
import hmac
import io
import secrets
import time

from flask import Blueprint, current_app, jsonify, render_template, request, session
from sqlalchemy import delete, or_, select
from sqlalchemy.exc import SQLAlchemyError

from models.talent_candidate import TalentCandidate
from models.web_lead import RateWindow
from services.talent_call.candidate_service import (
    AVAILABILITY,
    CAMPAIGNS,
    COUNTRIES,
    InvalidCandidate,
    register,
    validate,
)
from utils.admin_access import require_admin_roles
from utils.db_session import get_db_session

call_centers = Blueprint("call_centers", __name__)
restricted = require_admin_roles("administrador", "moderador")

CANDIDATES_PER_HOUR = 10

@call_centers.get("/call-centers")
@call_centers.get("/call-centers/")
def landing():
    """Presenta Talent Call y los servicios DPIA para call centers."""
    return render_template("callCenters/index.html")


@call_centers.get("/call-centers/servicios-ia")
@call_centers.get("/call-centers/servicios-ia/")
def servicios_ia():
    """Presenta las soluciones de inteligencia artificial para contact centers."""
    return render_template("callCenters/servicios_ia.html")


@call_centers.get("/call-centers/desarrollo")
@call_centers.get("/call-centers/desarrollo/")
def desarrollo():
    """Describe los servicios de desarrollo de software a medida de DPIA."""
    return render_template("callCenters/desarrollo.html")


@call_centers.get("/call-centers/soluciones")
@call_centers.get("/call-centers/soluciones/")
def soluciones():
    """Detalle de soluciones modulares para operaciones de contact center."""
    return render_template("callCenters/soluciones.html")


# ---------------------------------------------------------------------------
# Postulantes: formulario público para agentes
# ---------------------------------------------------------------------------

@call_centers.get("/postulate")
@call_centers.get("/postulate/")
@call_centers.get("/call-centers/postulate")
@call_centers.get("/call-centers/postulate/")
def postulate():
    """Formulario para que los agentes dejen sus datos en la base de Talent Call."""
    if "talent_csrf" not in session:
        session["talent_csrf"] = secrets.token_urlsafe(32)
    source = request.args.get("origen", "landing")
    response = current_app.make_response(
        render_template(
            "callCenters/postulate.html",
            csrf_token=session["talent_csrf"],
            source=source if source in {"landing", "facebook", "whatsapp", "referido", "otro"} else "landing",
        )
    )
    response.headers["Cache-Control"] = "no-store"
    return response


def _rate_limited(db_session, now):
    """Límite compartido entre workers: CANDIDATES_PER_HOUR envíos por IP y hora."""
    key = hmac.new(
        current_app.secret_key.encode(),
        f"talent:{request.remote_addr}:{now // 3600}".encode(),
        hashlib.sha256,
    ).hexdigest()
    dialect_name = db_session.get_bind().dialect.name
    db_session.execute(delete(RateWindow).where(RateWindow.expires_at < now))
    if dialect_name == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    elif dialect_name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    elif dialect_name in ("mysql", "mariadb"):
        from sqlalchemy.dialects.mysql import insert
    else:
        raise RuntimeError("Unsupported database dialect.")
    stmt = insert(RateWindow).values(key=key, count=1, expires_at=now + 3600)
    if dialect_name in ("mysql", "mariadb"):
        db_session.execute(stmt.on_duplicate_key_update(count=RateWindow.count + 1))
    else:
        db_session.execute(stmt.on_conflict_do_update(index_elements=["key"], set_={"count": RateWindow.count + 1}))
    count = db_session.execute(select(RateWindow.count).where(RateWindow.key == key)).scalar_one()
    return count > CANDIDATES_PER_HOUR


@call_centers.post("/call-centers/api/postulantes")
def create_candidate():
    if request.content_length is not None and request.content_length > 16 * 1024:
        return jsonify(ok=False, error="payload_too_large"), 413
    if request.headers.get("Origin") not in (None, request.host_url.rstrip("/"), "https://" + request.host):
        return jsonify(ok=False, error="invalid_origin"), 403
    payload = request.get_json(silent=True) if request.is_json else None
    if not isinstance(payload, dict):
        return jsonify(ok=False, error="invalid_fields"), 400
    supplied = payload.get("csrf_token")
    expected = session.get("talent_csrf")
    if not isinstance(supplied, str) or not expected or not hmac.compare_digest(supplied, expected):
        return jsonify(ok=False, error="invalid_csrf"), 403
    if payload.get("website"):
        return jsonify(ok=False, error="invalid_fields"), 400
    try:
        values = validate(payload)
        now = int(time.time())
        with get_db_session() as db_session:
            limited = _rate_limited(db_session, now)
        if limited:
            response = jsonify(ok=False, error="rate_limited")
            response.headers["Retry-After"] = str(3600 - now % 3600)
            return response, 429
        reference = register(values)
    except InvalidCandidate as exc:
        return jsonify(ok=False, error=str(exc)), 400
    except SQLAlchemyError:
        # No registrar datos personales en los logs.
        current_app.logger.error("Unable to persist a Talent Call candidate.")
        return jsonify(ok=False, error="storage_unavailable"), 503
    return jsonify(ok=True, reference=reference), 201


# ---------------------------------------------------------------------------
# Postulantes: administración
# ---------------------------------------------------------------------------

def _serialize(candidate):
    result = {column.name: getattr(candidate, column.name) for column in TalentCandidate.__table__.columns}
    result["created_at"] = candidate.created_at.isoformat() if candidate.created_at else None
    result["campaign_types"] = [item for item in (candidate.campaign_types or "").split(",") if item]
    return result


def _filtered_query(db_session):
    query = db_session.query(TalentCandidate)
    q = request.args.get("q", "").strip()[:120]
    city = request.args.get("city", "").strip()[:80]
    country = request.args.get("country", "")
    campaign = request.args.get("campaign", "")
    availability = request.args.get("availability", "")
    try:
        min_experience = max(0, int(request.args.get("min_experience", 0) or 0))
    except (TypeError, ValueError):
        min_experience = 0
    if q:
        query = query.filter(or_(*(column.contains(q, autoescape=True) for column in (
            TalentCandidate.name, TalentCandidate.whatsapp, TalentCandidate.email, TalentCandidate.notes,
        ))))
    if city:
        query = query.filter(TalentCandidate.city.contains(city, autoescape=True))
    if country in COUNTRIES:
        query = query.filter(TalentCandidate.country == country)
    if campaign in CAMPAIGNS:
        query = query.filter(TalentCandidate.campaign_types.contains(campaign, autoescape=True))
    if availability in AVAILABILITY:
        query = query.filter(TalentCandidate.availability == availability)
    if min_experience:
        query = query.filter(TalentCandidate.experience_years >= min_experience)
    return query.order_by(TalentCandidate.created_at.desc(), TalentCandidate.id.desc())


@call_centers.after_request
def private_admin_headers(response):
    if request.path.startswith("/admin"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response


@call_centers.get("/admin/postulantes")
def candidates_page():
    return render_template("admin/talent_candidates.html")


@call_centers.get("/admin/api/postulantes")
@restricted
def list_candidates():
    try:
        page = max(1, int(request.args.get("page", 1)))
        per_page = min(100, max(1, int(request.args.get("per_page", 25))))
    except (TypeError, ValueError):
        return jsonify(error="Paginación inválida"), 400
    with get_db_session() as db_session:
        query = _filtered_query(db_session)
        total = query.count()
        items = [_serialize(row) for row in query.offset((page - 1) * per_page).limit(per_page).all()]
    return jsonify(items=items, total=total, page=page, per_page=per_page)


@call_centers.get("/admin/api/postulantes.csv")
@restricted
def export_candidates():
    columns = ["created_at", "name", "whatsapp", "email", "city", "country", "experience_years",
               "campaign_types", "availability", "profile_url", "notes", "source"]
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(columns)
    with get_db_session() as db_session:
        for row in _filtered_query(db_session).limit(5000).all():
            data = _serialize(row)
            data["campaign_types"] = " / ".join(data["campaign_types"])
            # Evita que Excel interprete valores como fórmulas.
            writer.writerow([
                ("'" + str(data[c])) if str(data[c])[:1] in ("=", "+", "-", "@") and c != "whatsapp" else data[c]
                for c in columns
            ])
    response = current_app.response_class("\ufeff" + buffer.getvalue(), mimetype="text/csv")
    response.headers["Content-Disposition"] = "attachment; filename=postulantes-talent-call.csv"
    return response


@call_centers.delete("/admin/api/postulantes/<candidate_id>")
@restricted
def delete_candidate(candidate_id):
    with get_db_session() as db_session:
        candidate = db_session.get(TalentCandidate, candidate_id)
        if not candidate:
            return jsonify(error="Postulante no encontrado"), 404
        db_session.delete(candidate)
    return jsonify(ok=True)
