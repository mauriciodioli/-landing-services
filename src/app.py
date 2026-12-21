from flask import Flask, Response, request, abort
from flask_cors import CORS  # ⬅️ nuevo
from config import DATABASE_CONNECTION_URI
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from extensions import db, ma
from models.logs import Logs, init_request_logging, logs
import os
app = Flask(__name__)

# --- Config ---
app.secret_key = os.environ.get('SECRET_KEY', '*0984632')
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SECURE=os.environ.get('SESSION_COOKIE_SECURE', '1') == '1', SESSION_COOKIE_SAMESITE='Lax')
app.config["SQLALCHEMY_DATABASE_URI"] = DATABASE_CONNECTION_URI
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['SQLALCHEMY_POOL_SIZE'] = 10
app.config['SQLALCHEMY_POOL_RECYCLE'] = 280
app.config['SQLALCHEMY_MAX_OVERFLOW'] = 10
ALLOWED_ORIGINS = [
    # DEV
    "http://127.0.0.1:5001",
    "http://localhost:5001",
    # PROD (ajusta a tus dominios reales)
    "https://dpia.site",
    "https://www.dpia.site",
    # si usas IP directa para pruebas
    "http://54.234.169.22:5001",
    "http://54.234.169.22",
]

CORS(
    app,
    resources={r"/api/*": {"origins": ALLOWED_ORIGINS},r"/admin/*": {"origins": ALLOWED_ORIGINS}},    
    methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Requested-With"],
    supports_credentials=False,
    max_age=86400,
)
# Extensiones
db.init_app(app)
ma.init_app(app)
init_request_logging(app)

# Blueprints
from controllers.selenium_controller import selenium_controller
from controllers.conexionesSheet.datosSheet import datoSheet
from controllers.publicaciones import publicaciones
from controllers.conexionesSheet.conexion_externa import conexion_externa
from controllers.scrape_amazon_dpia import scrape_amazon_dpia
from controllers.filtro_publicacion import filtro_publicacion
from controllers.campania_telefonica import campania_telefonica
from controllers.repartos.repartos import repartos
from controllers.comercios.comercio_dashboard import comercio_dashboard
from controllers.comercios.comercio_crud import comercio_crud
from controllers.comercios.comercio_lookup import lookup
from routes.campania_telefonica_routes import campania_telefonica_bp
from controllers.course_participants import participants
from controllers.autenticacion import autenticacion
from controllers.callCenters.call_centers import call_centers
from controllers.album import album_bp
from controllers.web_landing import web_landing
from controllers.web_leads_admin import web_leads_admin



from popups.api import api
from controllers.popups.popup import popup

app.register_blueprint(selenium_controller)
app.register_blueprint(datoSheet)
app.register_blueprint(conexion_externa)
app.register_blueprint(publicaciones)
app.register_blueprint(scrape_amazon_dpia)
app.register_blueprint(filtro_publicacion)
app.register_blueprint(campania_telefonica)
app.register_blueprint(campania_telefonica_bp)
app.register_blueprint(api)
app.register_blueprint(popup)
app.register_blueprint(repartos)
app.register_blueprint(comercio_dashboard)
app.register_blueprint(comercio_crud)
app.register_blueprint(lookup)
app.register_blueprint(participants)
app.register_blueprint(autenticacion)
app.register_blueprint(call_centers)
app.register_blueprint(album_bp)
app.register_blueprint(web_landing)
app.register_blueprint(web_leads_admin)
app.register_blueprint(logs)

# ---------- SEO / GEO ----------
@app.route("/robots.txt", methods=["GET"])
def robots_txt():
    host = request.host.split(":")[0].lower()

    content = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /admin/\n"
        "Disallow: /api/\n"
        "\n"
        "User-agent: GPTBot\n"
        "Disallow: /\n"
    )

    if host in {"solutions.dpia.site", "web.dpia.site"}:
        content += f"\nSitemap: https://{host}/sitemap.xml\n"

    return Response(content, mimetype="text/plain")


@app.route("/sitemap.xml", methods=["GET"])
def sitemap_xml():
    host = request.host.split(":")[0].lower()

    domains = {
        "solutions.dpia.site": [
            "/",
            "/experiencia",
            "/call-centers",
        ],
        "web.dpia.site": [
            "/desarrollo-web/es/",
            "/desarrollo-web/en/",
            "/desarrollo-web/it/",
        ],
    }

    if host not in domains:
        abort(404)

    urls = "\n".join(
        f"    <url><loc>https://{host}{path}</loc></url>"
        for path in domains[host]
    )

    content = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{urls}
</urlset>
"""

    return Response(content, mimetype="application/xml")


# ---------- IndexNow ----------
INDEXNOW_KEY = "709d12438dbb4806bf01e9e61b4fdd49"

@app.route(f"/{INDEXNOW_KEY}.txt", methods=["GET"])
def indexnow_verification():
    host = request.host.split(":")[0].lower()

    if host not in {"solutions.dpia.site", "web.dpia.site"}:
        abort(404)

    return Response(INDEXNOW_KEY, mimetype="text/plain")
@app.teardown_appcontext
def cleanup_scoped_session(exc):
    try:
        db.session.remove()
    except Exception:
        pass

# ---------- Crear tablas (incluye 'popup') ----------
with app.app_context():
    from models.campania_contacto import CampaniaContacto
    from models.campania_telefonica import CampaniaTelefonica, ensure_campania_telefonica_schema
    from models.contacto_telefonico import ContactoTelefonico
    from models.historial_contacto import HistorialContacto
    from models.course_participant import CourseParticipant
    from models.web_lead import Lead, RateWindow
    from models.talent_candidate import TalentCandidate
    from models.album import Album, AlbumPage, AlbumMedia, AlbumExternalMedia, AlbumGift, assign_album_owner, ensure_album_schema

    # IMPORTA el/los modelos con LA MISMA instancia de db (extensions.db)
    try:
        from models.popupsm.popup import Popup  # si vive acá
    except Exception:
        from controllers.popups.popup import Popup  # si lo definiste ahí

    # Log de sanity check
    print("DB URL:", db.engine.url)
    print("Metadata antes:", list(db.metadata.tables.keys()))

    # Crea TODO lo mapeado
    db.create_all()
    ensure_album_schema(db.engine)
    assign_album_owner(db.engine, os.environ.get("ALBUM_LEGACY_SLUG", "ola-prod-9f8a7b6c5d4e3f2a1b0c9d8e7f6a5b4"), os.environ.get("ALBUM_LEGACY_OWNER_EMAIL", "Ola.soniewicka@gmail.com"))
    ensure_campania_telefonica_schema(db.engine)

    # Airbag extra: fuerza creación SOLO de popup si faltara
    Popup.__table__.create(bind=db.engine, checkfirst=True)

    print("Metadata después:", list(db.metadata.tables.keys()))
    print("Tablas creadas/verificadas (create_all).")
# Probar conexión
def test_db_connection():
    
    try:
        with app.app_context():
            db.engine.connect()
            
            print("Conexión exitosa a la base de datos.")
    except OperationalError as e:
        print(f"Error de conexión a la base de datos: {e}")
    except SQLAlchemyError as e:
        print(f"Error en SQLAlchemy: {e}")

test_db_connection()

if __name__ == '__main__':
    app.run(host="0.0.0.0", port=8300, debug=True, use_reloader=False)
