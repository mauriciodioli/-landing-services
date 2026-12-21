"""Validación y registro de postulantes de Talent Call."""
import re
import uuid
from urllib.parse import urlparse

from models.talent_candidate import TalentCandidate
from utils.db_session import get_db_session

COUNTRIES = {'AR', 'MX', 'PA', 'UY', 'CL', 'PE', 'CO', 'OT'}
CAMPAIGNS = {'ventas', 'cobranzas', 'atencion', 'encuestas', 'soporte'}
AVAILABILITY = {'manana', 'tarde', 'noche', 'full_time', 'part_time', 'flexible'}
SOURCES = {'landing', 'facebook', 'whatsapp', 'referido', 'otro'}


class InvalidCandidate(ValueError):
    pass


def _text(payload, name, minimum, maximum, required=True):
    value = payload.get(name, '')
    if value is None:
        value = ''
    if not isinstance(value, str) or '\x00' in value:
        raise InvalidCandidate('invalid_fields')
    value = value.strip()
    if not value and not required:
        return ''
    if not minimum <= len(value) <= maximum:
        raise InvalidCandidate('invalid_fields')
    return value


def validate(payload):
    if not isinstance(payload, dict):
        raise InvalidCandidate('invalid_fields')

    result = {
        'name': _text(payload, 'name', 2, 120),
        'whatsapp': _text(payload, 'whatsapp', 1, 30),
        'email': _text(payload, 'email', 3, 254, required=False),
        'city': _text(payload, 'city', 2, 80),
        'profile_url': _text(payload, 'profile_url', 8, 500, required=False),
        'notes': _text(payload, 'notes', 0, 1000, required=False),
    }

    digits = re.sub(r'\D', '', result['whatsapp'])
    if not re.fullmatch(r'\+?[\d\s().-]+', result['whatsapp']) or not 8 <= len(digits) <= 15:
        raise InvalidCandidate('invalid_whatsapp')
    result['whatsapp'] = ('+' if result['whatsapp'].startswith('+') else '') + digits

    if result['email'] and not re.fullmatch(r'[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+', result['email']):
        raise InvalidCandidate('invalid_email')

    if result['profile_url']:
        parsed = urlparse(result['profile_url'])
        if parsed.scheme not in ('http', 'https') or not parsed.netloc:
            raise InvalidCandidate('invalid_profile_url')

    country = payload.get('country', 'AR')
    if not isinstance(country, str) or country not in COUNTRIES:
        raise InvalidCandidate('invalid_fields')
    result['country'] = country

    experience = payload.get('experience_years')
    if isinstance(experience, str) and experience.isdigit():
        experience = int(experience)
    if isinstance(experience, bool) or not isinstance(experience, int) or not 0 <= experience <= 40:
        raise InvalidCandidate('invalid_fields')
    result['experience_years'] = experience

    campaigns = payload.get('campaign_types')
    if not isinstance(campaigns, list) or not campaigns or any(item not in CAMPAIGNS for item in campaigns):
        raise InvalidCandidate('invalid_campaigns')
    result['campaign_types'] = ','.join(sorted(set(campaigns)))

    availability = payload.get('availability')
    if not isinstance(availability, str) or availability not in AVAILABILITY:
        raise InvalidCandidate('invalid_fields')
    result['availability'] = availability

    source = payload.get('source', 'landing')
    result['source'] = source if isinstance(source, str) and source in SOURCES else 'landing'

    if payload.get('privacy_consent') is not True:
        raise InvalidCandidate('privacy_required')
    return result


def register(values):
    reference = str(uuid.uuid4())
    with get_db_session() as session:
        session.add(TalentCandidate(id=reference, **values))
    return reference
