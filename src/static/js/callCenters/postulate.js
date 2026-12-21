(() => {
  'use strict';
  const form = document.getElementById('candidateForm');
  if (!form) return;
  const status = document.getElementById('candidateStatus');
  const submit = document.getElementById('candidateSubmit');
  const messages = {
    invalid_whatsapp: 'Revisá el número de WhatsApp: incluí el código de país y de área.',
    invalid_email: 'El correo no parece válido.',
    invalid_profile_url: 'El link al CV o LinkedIn tiene que empezar con https://',
    invalid_campaigns: 'Elegí al menos un tipo de campaña.',
    privacy_required: 'Para enviar tus datos tenés que aceptar la autorización.',
    rate_limited: 'Recibimos muchos envíos desde tu conexión. Probá de nuevo en un rato.',
    invalid_csrf: 'La página caducó. Recargala y volvé a intentar.',
    storage_unavailable: 'No pudimos guardar tus datos ahora. Probá de nuevo en unos minutos.',
  };
  const setStatus = (text, kind) => {
    status.textContent = text;
    status.dataset.kind = kind || '';
  };

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const data = new FormData(form);
    const campaigns = data.getAll('campaign_types');
    if (!form.checkValidity()) {
      form.reportValidity();
      return;
    }
    if (!campaigns.length) {
      setStatus(messages.invalid_campaigns, 'error');
      return;
    }
    const payload = {
      csrf_token: data.get('csrf_token'),
      website: data.get('website') || '',
      source: data.get('source') || 'landing',
      name: data.get('name'),
      whatsapp: data.get('whatsapp'),
      city: data.get('city'),
      country: data.get('country'),
      experience_years: Number(data.get('experience_years')),
      availability: data.get('availability'),
      campaign_types: campaigns,
      email: data.get('email') || '',
      profile_url: data.get('profile_url') || '',
      notes: data.get('notes') || '',
      privacy_consent: form.elements.privacy_consent.checked,
    };
    submit.disabled = true;
    setStatus('Enviando…');
    try {
      const response = await fetch('/call-centers/api/postulantes', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(payload),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok || !result.ok) throw new Error(messages[result.error] || 'Revisá los datos e intentá de nuevo.');
      form.reset();
      setStatus('¡Listo! Ya estás en nuestra base. Te escribimos por WhatsApp cuando haya una campaña para tu perfil.', 'ok');
    } catch (error) {
      setStatus(error.message, 'error');
    } finally {
      submit.disabled = false;
    }
  });
})();
