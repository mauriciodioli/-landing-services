(async () => {
  'use strict';
  const admin = window.DPIAAdmin;
  if (!await admin.ready(true)) return;
  const $ = id => document.getElementById(id);
  const body = $('candidatesBody');
  const labels = {
    ventas: 'Ventas', cobranzas: 'Cobranzas', atencion: 'Atención', soporte: 'Soporte', encuestas: 'Encuestas',
    manana: 'Mañana', tarde: 'Tarde', noche: 'Noche', part_time: 'Part time', full_time: 'Full time', flexible: 'Flexible',
  };
  const experience = years => years === 0 ? 'Sin experiencia' : years === 1 ? 'Menos de 1 año' : years === 2 ? '1 a 2 años' : years <= 5 ? '3 a 5 años' : 'Más de 5 años';
  let page = 1, total = 0, sequence = 0;

  const filters = () => new URLSearchParams({
    q: $('candidateSearch').value, city: $('cityFilter').value, country: $('countryFilter').value,
    campaign: $('campaignFilter').value, availability: $('availabilityFilter').value, min_experience: $('experienceFilter').value,
  });

  function cell(row, text, className = '') {
    const td = document.createElement('td');
    td.textContent = text;
    td.className = className;
    row.append(td);
    return td;
  }

  async function load() {
    const id = ++sequence;
    $('candidateStatus').textContent = 'Cargando postulantes…';
    try {
      const params = filters();
      params.set('page', page);
      params.set('per_page', 25);
      const result = await admin.request('/admin/api/postulantes?' + params);
      if (id !== sequence) return;
      total = result.total;
      if (page > 1 && (page - 1) * 25 >= total) { page--; return load(); }
      body.replaceChildren();
      for (const item of result.items) {
        const tr = document.createElement('tr');
        const contact = cell(tr, item.name + '\n', 'lead-description');
        const wa = document.createElement('a');
        wa.href = 'https://wa.me/' + item.whatsapp.replace(/\D/g, '');
        wa.target = '_blank';
        wa.rel = 'noopener';
        wa.textContent = item.whatsapp;
        contact.append(wa);
        if (item.email) contact.append('\n' + item.email);
        cell(tr, item.city + ' (' + item.country + ')');
        cell(tr, experience(item.experience_years) + '\n' + item.campaign_types.map(c => labels[c] || c).join(', '), 'lead-description');
        cell(tr, labels[item.availability] || item.availability);
        cell(tr, new Date(item.created_at).toLocaleString());
        const actions = cell(tr, '', 'actions');
        if (item.profile_url) {
          const link = document.createElement('a');
          link.href = item.profile_url;
          link.target = '_blank';
          link.rel = 'noopener noreferrer';
          link.textContent = 'CV / perfil';
          actions.append(link);
        }
        const remove = document.createElement('button');
        remove.type = 'button';
        remove.className = 'danger';
        remove.textContent = 'Eliminar';
        remove.addEventListener('click', async () => {
          if (!confirm('¿Eliminar definitivamente los datos de ' + item.name + '?')) return;
          remove.disabled = true;
          try {
            await admin.request('/admin/api/postulantes/' + encodeURIComponent(item.id), {method: 'DELETE'});
            await load();
          } catch (error) {
            $('candidateStatus').textContent = error.message;
            remove.disabled = false;
          }
        });
        actions.append(remove);
        if (item.notes) tr.title = item.notes;
        body.append(tr);
      }
      const pages = Math.max(1, Math.ceil(total / 25));
      $('pageInfo').textContent = 'Página ' + page + ' de ' + pages + ' · ' + total + ' postulantes';
      $('previousPage').disabled = page <= 1;
      $('nextPage').disabled = page >= pages;
      $('candidateStatus').textContent = total ? '' : 'No hay postulantes con esos filtros.';
    } catch (error) {
      if (id === sequence) $('candidateStatus').textContent = error.message;
    }
  }

  async function exportCsv() {
    const headers = {};
    const token = sessionStorage.getItem('participants-admin-token');
    if (token) headers.Authorization = 'Bearer ' + token;
    else {
      let credentials = null;
      try { credentials = JSON.parse(sessionStorage.getItem('participants-admin-credentials') || 'null'); } catch (_) {}
      if (credentials) headers.Authorization = 'Basic ' + btoa(unescape(encodeURIComponent(credentials.email + ':' + credentials.password)));
    }
    $('candidateStatus').textContent = 'Preparando CSV…';
    try {
      const response = await fetch('/admin/api/postulantes.csv?' + filters(), {headers});
      if (!response.ok) throw new Error('No se pudo descargar el CSV');
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement('a');
      link.href = url;
      link.download = 'postulantes-talent-call.csv';
      document.body.append(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      $('candidateStatus').textContent = '';
    } catch (error) {
      $('candidateStatus').textContent = error.message;
    }
  }

  $('candidateFilters').addEventListener('submit', event => { event.preventDefault(); page = 1; load(); });
  $('previousPage').addEventListener('click', () => { if (page > 1) { page--; load(); } });
  $('nextPage').addEventListener('click', () => { page++; load(); });
  $('exportCandidates').addEventListener('click', exportCsv);
  load();
})();
