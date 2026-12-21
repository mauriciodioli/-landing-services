import sys
import tempfile
import unittest
from pathlib import Path

from flask import Flask
from sqlalchemy import func, select, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from extensions import db
from controllers.callCenters.call_centers import call_centers
from models.talent_candidate import TalentCandidate
from models.web_lead import RateWindow  # noqa: F401  (crea la tabla del límite de envíos)

HOST = 'https://call.dpia.site'


class TalentCandidateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(__file__).resolve().parents[1] / 'src'
        self.app = Flask(__name__, template_folder=str(root / 'templates'), static_folder=str(root / 'static'))
        self.app.config.update(
            TESTING=True,
            SECRET_KEY='test-secret',
            SQLALCHEMY_DATABASE_URI='sqlite:///' + self.temp.name + '/db.sqlite',
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
        )
        db.init_app(self.app)
        self.app.register_blueprint(call_centers)
        with self.app.app_context():
            db.create_all()
            with db.engine.begin() as conn:
                conn.execute(text('CREATE TABLE usuarios (id INTEGER PRIMARY KEY, correo_electronico VARCHAR(254), activo INTEGER, roll VARCHAR(40), token VARCHAR(100))'))
                conn.execute(text("INSERT INTO usuarios (id, activo, roll, token) VALUES (1, 1, 'ADMINISTRADOR', 'admin-token'), (2, 1, 'USUARIO', 'user-token')"))
            self.engine = db.engine
        self.client = self.app.test_client()
        page = self.client.get('/postulate', base_url=HOST)
        self.assertEqual(page.status_code, 200)
        with self.client.session_transaction(base_url=HOST) as session:
            self.csrf = session['talent_csrf']

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
        self.engine.dispose()
        self.temp.cleanup()

    def payload(self, **changes):
        value = dict(
            csrf_token=self.csrf, website='', source='facebook', name='Agente Prueba',
            whatsapp='+54 9 351 555-1234', city='Córdoba', country='AR', experience_years=2,
            availability='tarde', campaign_types=['ventas', 'atencion'], email='',
            profile_url='https://www.linkedin.com/in/agente', notes='Experiencia en seguros', privacy_consent=True,
        )
        value.update(changes)
        return value

    def post(self, **changes):
        return self.client.post('/call-centers/api/postulantes', base_url=HOST, json=self.payload(**changes))

    def count(self):
        with self.engine.connect() as conn:
            return conn.execute(select(func.count()).select_from(TalentCandidate)).scalar_one()

    def admin(self, path, token='admin-token', method='GET'):
        return self.client.open(path, method=method, base_url=HOST, headers={'Authorization': 'Bearer ' + token})

    def test_form_page_renders(self):
        r = self.client.get('/call-centers/postulate?origen=facebook', base_url=HOST)
        self.assertEqual(r.status_code, 200)
        self.assertIn(b'candidateForm', r.data)
        self.assertIn(b'value="facebook"', r.data)

    def test_valid_candidate_is_stored_normalized(self):
        r = self.post()
        self.assertEqual(r.status_code, 201, r.get_json())
        self.assertTrue(r.get_json()['ok'])
        with self.app.app_context():
            row = db.session.execute(select(TalentCandidate)).scalar_one()
            self.assertEqual(row.whatsapp, '+5493515551234')
            self.assertEqual(row.campaign_types, 'atencion,ventas')
            self.assertEqual(row.source, 'facebook')

    def test_rejections(self):
        cases = [
            (dict(privacy_consent=False), 'privacy_required'),
            (dict(whatsapp='123'), 'invalid_whatsapp'),
            (dict(campaign_types=[]), 'invalid_campaigns'),
            (dict(campaign_types=['hacking']), 'invalid_campaigns'),
            (dict(profile_url='javascript:alert(1)'), 'invalid_profile_url'),
            (dict(email='no-es-mail'), 'invalid_email'),
            (dict(availability='siempre'), 'invalid_fields'),
            (dict(experience_years=99), 'invalid_fields'),
            (dict(name='A'), 'invalid_fields'),
        ]
        for changes, error in cases:
            with self.subTest(changes=changes):
                r = self.post(**changes)
                self.assertEqual(r.status_code, 400)
                self.assertEqual(r.get_json()['error'], error)
        self.assertEqual(self.count(), 0)

    def test_csrf_honeypot_and_origin(self):
        self.assertEqual(self.post(csrf_token='wrong').status_code, 403)
        self.assertEqual(self.post(website='http://spam').status_code, 400)
        r = self.client.post('/call-centers/api/postulantes', base_url=HOST, json=self.payload(), headers={'Origin': 'https://evil.example'})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.count(), 0)

    def test_rate_limit(self):
        for _ in range(10):
            self.assertEqual(self.post().status_code, 201)
        r = self.post()
        self.assertEqual(r.status_code, 429)
        self.assertIn('Retry-After', r.headers)
        self.assertEqual(self.count(), 10)

    def test_admin_listing_filters_export_and_delete(self):
        self.post()
        self.post(name='Otra Persona', city='Guadalajara', country='MX', campaign_types=['cobranzas'], experience_years=6)
        self.assertEqual(self.admin('/admin/api/postulantes', token='user-token').status_code, 403)
        self.assertEqual(self.client.get('/admin/api/postulantes', base_url=HOST).status_code, 401)

        r = self.admin('/admin/api/postulantes')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()['total'], 2)
        self.assertEqual(r.headers['Cache-Control'], 'no-store')

        r = self.admin('/admin/api/postulantes?country=MX&campaign=cobranzas&min_experience=3')
        items = r.get_json()['items']
        self.assertEqual([item['name'] for item in items], ['Otra Persona'])

        r = self.admin('/admin/api/postulantes?city=córdoba')
        self.assertEqual(r.get_json()['total'], 1)

        csv_response = self.admin('/admin/api/postulantes.csv')
        self.assertEqual(csv_response.status_code, 200)
        body = csv_response.get_data(as_text=True)
        self.assertIn('Agente Prueba', body)
        self.assertIn('Otra Persona', body)

        candidate_id = items[0]['id']
        self.assertEqual(self.admin('/admin/api/postulantes/' + candidate_id, method='DELETE').status_code, 200)
        self.assertEqual(self.count(), 1)

    def test_csv_neutralizes_formulas(self):
        self.post(notes='=HYPERLINK("http://x")')
        body = self.admin('/admin/api/postulantes.csv').get_data(as_text=True)
        self.assertIn("'=HYPERLINK", body)


if __name__ == '__main__':
    unittest.main()
