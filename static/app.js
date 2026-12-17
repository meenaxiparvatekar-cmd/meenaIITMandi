(() => {
  'use strict';

  const state = {
    activeView: 'discover',
    catalog: { hero: {}, products: [], deliveries: [] },
    sources: [],
    stats: {},
    expandedLogs: false,
  };

  function esc(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  async function apiJson(url, options = {}) {
    const resp = await fetch(url, options);
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      throw new Error(data.detail || `Request failed (${resp.status})`);
    }
    return data;
  }

  // ---------- View Navigation ----------
  function switchView(viewName) {
    state.activeView = viewName;
    ['discover', 'assistant', 'mydata'].forEach(v => {
      const el = document.getElementById(`view-${v}`);
      if (el) el.hidden = v !== viewName;
    });

    document.querySelectorAll('.view-tab-btn').forEach(btn => {
      const isTarget = btn.dataset.viewTab === viewName;
      btn.classList.toggle('bg-surface-container-low', isTarget);
      btn.classList.toggle('text-on-surface', isTarget);
      btn.classList.toggle('text-label-lg', isTarget);
      btn.classList.toggle('text-on-surface-variant', !isTarget);
      btn.classList.toggle('text-body-md', !isTarget);
      const status = btn.querySelector('.tab-status');
      if (status && btn.dataset.viewTab === 'discover') {
        status.textContent = isTarget ? 'ACTIVE' : 'VIEW';
        status.classList.toggle('text-accent', isTarget);
        status.classList.toggle('text-on-surface-variant', !isTarget);
      }
    });

    if (viewName === 'mydata') {
      loadSources();
    }
  }

  // ---------- Catalog & Discover Rendering ----------
  function placeholderSvg(brand) {
    const label = esc((brand || 'SÉLECTIF').toUpperCase().slice(0, 18));
    return `data:image/svg+xml;utf8,${encodeURIComponent(
      `<svg xmlns="http://www.w3.org/2000/svg" width="320" height="320" viewBox="0 0 320 320"><rect width="320" height="320" fill="#F7F7F7"/><rect x="52" y="72" width="216" height="176" fill="#FFFFFF" stroke="#E2E2E2" stroke-width="2"/><text x="160" y="164" text-anchor="middle" font-family="monospace" font-size="13" fill="#555555">${label}</text></svg>`
    )}`;
  }

  function renderCatalog() {
    const products = state.catalog.products || [];
    const register = document.getElementById('product-register');
    const ledgerBody = document.getElementById('ledger-tbody');
    const heroCount = document.getElementById('hero-live-count');
    const headerBadge = document.getElementById('header-vector-badge');

    if (heroCount) {
      heroCount.textContent = `${String(products.length).padStart(2, '0')} LIVE OFFERS`;
    }
    if (headerBadge) {
      headerBadge.textContent = `${String(products.length).padStart(2, '0')} OFFERS`;
    }

    register.innerHTML = products.map((p, idx) => {
      const imgSrc = p.image ? esc(p.image) : placeholderSvg(p.brand);
      const fallback = placeholderSvg(p.brand);
      const origHtml = p.original_price
        ? ` <span class="text-on-surface-variant line-through">$${Number(p.original_price).toFixed(0)}</span>`
        : '';
      const searchBlob = esc(
        `${p.brand} ${p.name} ${p.promo_code} ${p.category} ${p.offer_summary} ${p.notes || ''}`.toLowerCase()
      );
      return `
        <article data-category="${esc(p.category)}" data-offer="${esc(p.offer_type)}" data-speed="${esc(p.delivery_speed)}" data-search="${searchBlob}"
          class="product-card bg-surface border-b sm:border-r border-outline-variant rounded-none flex flex-col justify-between">
          <header class="flex items-center justify-between px-gutter-md pt-gutter-md pb-gutter-xs bg-surface-container-low">
            <span class="font-label text-label-sm text-on-surface-variant tabular-nums">${esc(p.index || String(idx + 1).padStart(2, '0'))}</span>
            <span class="font-label text-label-sm text-on-surface bg-surface px-gutter-xs border border-outline-variant tabular-nums">${esc(p.offer_badge)}</span>
          </header>
          <div class="bg-surface-container-low px-gutter-lg py-gutter-md flex items-center justify-center aspect-square">
            <img src="${imgSrc}" onerror="this.onerror=null;this.src='${fallback}';" alt="${esc(p.brand)} ${esc(p.name)}" class="w-4/5 h-4/5 object-contain mix-blend-multiply">
          </div>
          <div class="p-gutter-md border-t border-outline-variant bg-surface flex flex-col gap-gutter-xs">
            <div class="flex items-center justify-between gap-gutter-xs">
              <span class="font-label text-label-sm text-on-surface-variant">${esc(p.brand.toUpperCase())}</span>
              <span class="font-label text-label-sm text-success tabular-nums">${esc(p.delivery_label)}</span>
            </div>
            <h3 class="font-headline text-headline-sm text-on-surface truncate">${esc(p.name)}</h3>
            <div class="flex items-center justify-between pt-gutter-xs">
              <span class="font-label text-label-md text-on-surface tabular-nums">$${Number(p.price).toFixed(2)}${origHtml}</span>
              <button type="button" data-code="${esc(p.promo_code)}" class="copy-code-btn font-label text-label-sm text-accent hover:underline">
                <span>${esc(p.promo_code)}</span>
              </button>
            </div>
          </div>
        </article>
      `;
    }).join('');

    ledgerBody.innerHTML = products.map(p => `
      <tr class="hover:bg-surface-container-low transition-colors duration-100">
        <td class="px-gutter-lg py-gutter-md font-headline text-label-lg text-on-surface">${esc(p.brand)}</td>
        <td class="px-gutter-md py-gutter-md font-body text-body-md text-on-surface-variant">${esc(p.offer_summary)}</td>
        <td class="px-gutter-md py-gutter-md font-label text-label-md text-on-surface tabular-nums">${esc(p.promo_code)}</td>
        <td class="px-gutter-md py-gutter-md font-label text-label-sm text-success tabular-nums">${esc(p.courier_window)}</td>
        <td class="px-gutter-lg py-gutter-md text-right">
          <button type="button" data-code="${esc(p.promo_code)}" class="copy-code-btn font-label text-label-sm text-accent hover:underline">
            <span>COPY</span>
          </button>
        </td>
      </tr>
    `).join('');

    bindCopyButtons();
    applyFilters();
  }

  function renderDeliveries() {
    const deliveries = state.catalog.deliveries || [];
    const container = document.getElementById('deliveries-container');
    const countEl = document.getElementById('deliveries-count');
    if (countEl) countEl.textContent = `${String(deliveries.length).padStart(2, '0')} ACTIVE`;

    container.innerHTML = deliveries.map(d => {
      const badgeCls = d.status_tone === 'success'
        ? 'bg-success-container text-on-success-container'
        : 'bg-warning-container text-on-warning-container';
      const barCls = d.status_tone === 'success' ? 'bg-success' : 'bg-warning';
      const stepsHtml = Array.from({ length: d.total_steps }, (_, i) =>
        `<div class="h-1 ${i < d.step ? barCls : 'bg-outline-variant'}"></div>`
      ).join('');
      const logsHtml = (d.logs || []).map(l => `<span>${esc(l)}</span>`).join('');
      const targetId = `route-${esc(d.order_id)}`;

      return `
        <article class="bg-surface border border-outline-variant rounded-none p-gutter-md flex flex-col gap-gutter-sm">
          <header class="flex items-center justify-between">
            <span class="font-label text-label-sm text-on-surface-variant tabular-nums">${esc(d.order_id)}</span>
            <span class="inline-flex items-center justify-center ${badgeCls} px-gutter-xs py-gutter-xs font-label text-label-sm">${esc(d.status)}</span>
          </header>
          <div>
            <h3 class="font-headline text-headline-sm text-on-surface">${esc(d.title)}</h3>
            <p class="font-body text-body-md text-on-surface-variant tabular-nums">${esc(d.eta)}</p>
          </div>
          <div class="grid grid-cols-4 gap-gutter-xs py-gutter-xs">${stepsHtml}</div>
          <div id="${targetId}" ${state.expandedLogs ? '' : 'hidden'} class="route-log-box pt-gutter-xs border-t border-outline-variant font-label text-label-sm text-on-surface-variant flex flex-col gap-gutter-xs">
            ${logsHtml}
          </div>
          <footer class="pt-gutter-sm border-t border-outline-variant flex items-center justify-between">
            <span class="font-label text-label-sm text-on-surface-variant tabular-nums">STEP ${d.step}/${d.total_steps}</span>
            <button type="button" data-target="${targetId}" class="toggle-route-btn font-label text-label-md text-accent hover:underline">
              <span>${state.expandedLogs ? 'Hide Log' : 'Courier Log'}</span>
            </button>
          </footer>
        </article>
      `;
    }).join('');

    document.querySelectorAll('.toggle-route-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const target = document.getElementById(btn.dataset.target);
        if (!target) return;
        target.hidden = !target.hidden;
        const span = btn.querySelector('span');
        if (span) span.textContent = target.hidden ? 'Courier Log' : 'Hide Log';
      });
    });
  }

  function bindCopyButtons() {
    document.querySelectorAll('.copy-code-btn, #copy-hero-code').forEach(btn => {
      if (btn.dataset.boundCopy) return;
      btn.dataset.boundCopy = '1';
      btn.addEventListener('click', () => {
        const code = btn.dataset.code;
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(code).catch(() => {});
        }
        const span = btn.querySelector('span');
        if (!span) return;
        const orig = span.textContent;
        span.textContent = 'COPIED ✓';
        setTimeout(() => { span.textContent = orig; }, 1400);
      });
    });
  }

  function applyFilters() {
    const searchInput = document.getElementById('search-input');
    const cards = Array.from(document.querySelectorAll('.product-card'));
    const catBoxes = Array.from(document.querySelectorAll('.filter-cat'));
    const offerBoxes = Array.from(document.querySelectorAll('.filter-offer'));
    const speedBoxes = Array.from(document.querySelectorAll('.filter-speed'));

    const q = (searchInput?.value || '').trim().toLowerCase();
    const cats = catBoxes.filter(c => c.checked).map(c => c.value);
    const offers = offerBoxes.filter(c => c.checked).map(c => c.value);
    const speeds = speedBoxes.filter(c => c.checked).map(c => c.value);

    let shown = 0;
    cards.forEach(card => {
      const matchQ = !q || (card.dataset.search || '').includes(q);
      const matchCat = cats.length === 0 || cats.includes(card.dataset.category);
      const matchOffer = offers.length === 0 || offers.includes(card.dataset.offer);
      const matchSpeed = speeds.length === 0 || speeds.includes(card.dataset.speed);
      const visible = matchQ && matchCat && matchOffer && matchSpeed;
      card.hidden = !visible;
      if (visible) shown++;
    });

    const total = cards.length;
    const visibleCount = document.getElementById('visible-count');
    const emptyState = document.getElementById('empty-state');
    const resetTop = document.getElementById('reset-filters-top');
    if (visibleCount) {
      visibleCount.textContent = `SHOWING ${String(shown).padStart(2, '0')} OF ${String(total).padStart(2, '0')}`;
    }
    if (emptyState) emptyState.hidden = shown > 0;
    const hasFilters = q.length > 0 || cats.length > 0 || offers.length > 0 || speeds.length > 0;
    if (resetTop) resetTop.classList.toggle('hidden', !hasFilters);
  }

  // ---------- Telemetry & Sources ----------
  function updateStatsUi(stats) {
    if (!stats) return;
    state.stats = stats;
    const navCount = document.getElementById('header-sources-count');
    const ragStats = document.getElementById('rag-stats-label');
    if (navCount) navCount.textContent = String(stats.total_sources ?? 0).padStart(2, '0');
    if (ragStats) ragStats.textContent = `${stats.total_sources ?? 0} VERIFIED SOURCES`;

    const sCol = document.getElementById('stat-collection');
    const sVec = document.getElementById('stat-vectors');
    const sSrc = document.getElementById('stat-sources');
    const sCus = document.getElementById('stat-custom');
    if (sCol) sCol.textContent = 'Local Vector Index';
    if (sVec) sVec.textContent = String(stats.total_vectors ?? 0);
    if (sSrc) sSrc.textContent = String(stats.total_sources ?? 0);
    if (sCus) sCus.textContent = String(stats.custom_sources ?? 0);
  }

  async function loadCatalog() {
    const data = await apiJson('/api/catalog');
    state.catalog = data;
    renderCatalog();
    renderDeliveries();
  }

  async function loadHealth() {
    const data = await apiJson('/api/health');
    updateStatsUi(data.vector_db);
  }

  async function loadSources() {
    const data = await apiJson('/api/sources');
    state.sources = data.sources || [];
    updateStatsUi(data.stats);
    renderSourcesTable();
  }

  function renderSourcesTable() {
    const tbody = document.getElementById('sources-tbody');
    const countLabel = document.getElementById('sources-table-count');
    if (countLabel) countLabel.textContent = `${state.sources.length} SOURCES`;

    if (!state.sources.length) {
      tbody.innerHTML = `<tr><td colspan="5" class="px-gutter-lg py-gutter-lg font-body text-body-md text-on-surface-variant">No sources indexed yet.</td></tr>`;
      return;
    }

    tbody.innerHTML = state.sources.map(src => {
      const isUser = src.source_type === 'upload' || src.source_type === 'note' || src.source_id.startsWith('catalog-custom-');
      const badgeTone = isUser ? 'bg-success-container text-on-success-container' : 'bg-surface-container text-on-surface';
      return `
        <tr class="hover:bg-surface-container-low">
          <td class="px-gutter-md py-gutter-md max-w-[260px]">
            <div class="font-headline text-label-lg text-on-surface truncate">${esc(src.source_name)}</div>
            <div class="font-body text-body-md text-on-surface-variant truncate">${esc(src.preview)}</div>
          </td>
          <td class="px-gutter-sm py-gutter-md">
            <span class="px-gutter-xs py-gutter-xs font-label text-label-sm uppercase ${badgeTone}">${esc(src.source_type)}</span>
          </td>
          <td class="px-gutter-sm py-gutter-md font-label text-label-sm text-on-surface-variant uppercase">${esc(src.category)}</td>
          <td class="px-gutter-sm py-gutter-md font-label text-label-md text-on-surface tabular-nums">${src.chunk_count}</td>
          <td class="px-gutter-md py-gutter-md text-right whitespace-nowrap">
            <button type="button" data-inspect-id="${esc(src.source_id)}" class="inspect-source-btn font-label text-label-sm text-accent hover:underline mr-gutter-sm">INSPECT</button>
            <button type="button" data-delete-id="${esc(src.source_id)}" class="delete-source-btn font-label text-label-sm text-error hover:underline">DELETE</button>
          </td>
        </tr>
      `;
    }).join('');

    document.querySelectorAll('.inspect-source-btn').forEach(btn => {
      btn.addEventListener('click', () => inspectSource(btn.dataset.inspectId));
    });
    document.querySelectorAll('.delete-source-btn').forEach(btn => {
      btn.addEventListener('click', () => deleteSource(btn.dataset.deleteId));
    });
  }

  async function inspectSource(sourceId) {
    const label = document.getElementById('inspector-source-label');
    const body = document.getElementById('chunk-inspector-body');
    label.textContent = 'LOADING...';
    try {
      const data = await apiJson(`/api/sources/${encodeURIComponent(sourceId)}`);
      label.textContent = `${data.chunks.length} CHUNKS`;
      body.innerHTML = data.chunks.map(c => `
        <div class="p-gutter-md border border-outline-variant bg-surface-container-low">
          <div class="flex items-center justify-between mb-gutter-xs">
            <span class="font-label text-label-sm text-on-surface">CHUNK ${c.chunk_index}/${c.total_chunks}</span>
            <span class="font-label text-label-sm text-on-surface-variant uppercase">${esc(c.category)}</span>
          </div>
          <p class="font-body text-body-md text-on-surface whitespace-pre-wrap">${esc(c.text)}</p>
        </div>
      `).join('');
    } catch (err) {
      label.textContent = 'ERROR';
      body.innerHTML = `<p class="font-body text-body-md text-error">${esc(err.message)}</p>`;
    }
  }

  async function deleteSource(sourceId) {
    try {
      const data = await apiJson(`/api/sources/${encodeURIComponent(sourceId)}`, { method: 'DELETE' });
      updateStatsUi(data.stats);
      showIngestFeedback(`Deleted source (${data.chunks_removed} vector chunks removed).`, 'success');
      await Promise.all([loadSources(), loadCatalog()]);
    } catch (err) {
      showIngestFeedback(err.message, 'error');
    }
  }

  // ---------- RAG Query & Citation Rendering ----------
  function formatAnswerWithClickableCitations(answerText) {
    const escaped = esc(answerText);
    const linked = escaped.replace(/\[(\d+)\]/g, (_, num) =>
      `<button type="button" data-cite-jump="${num}" class="inline-cite-btn inline-flex items-center px-gutter-xs mx-0.5 bg-accent text-on-accent font-label text-label-sm hover:opacity-80">[${num}]</button>`
    );
    return linked.replace(/\n/g, '<br>');
  }

  function renderCitationsPanel(result) {
    const list = document.getElementById('citations-list');
    const badge = document.getElementById('citation-confidence-badge');
    const citations = result.citations || [];

    const conf = result.confidence || 'LOW';
    badge.textContent = `${conf} TRUST · ${result.top_trust_score ?? 0}% TOP MATCH`;
    badge.className = 'font-label text-label-sm px-gutter-xs py-gutter-xs border border-outline-variant ' + (
      conf === 'HIGH' ? 'bg-success-container text-on-success-container'
        : conf === 'MEDIUM' ? 'bg-warning-container text-on-warning-container'
        : 'bg-surface text-on-surface-variant'
    );

    if (!citations.length) {
      list.innerHTML = `
        <div class="p-gutter-md border border-outline-variant bg-surface-container-low">
          <p class="font-label text-label-sm text-on-surface-variant">0 MATCHING CHUNKS IN CHROMADB</p>
          <p class="font-body text-body-md text-on-surface-variant mt-gutter-xs">No vector records matched this query. Upload a document or add a note under My Data.</p>
        </div>
      `;
      return;
    }

    list.innerHTML = citations.map(c => {
      const scoreTone = c.trust_score >= 45
        ? 'bg-success-container text-on-success-container'
        : c.trust_score >= 25
        ? 'bg-warning-container text-on-warning-container'
        : 'bg-surface-container text-on-surface-variant';
      return `
        <article id="citation-card-${c.citation_number}" class="citation-card border border-outline-variant bg-surface p-gutter-md flex flex-col gap-gutter-sm transition-colors duration-100">
          <header class="flex items-center justify-between gap-gutter-sm">
            <div class="flex items-center gap-gutter-xs">
              <span class="bg-primary text-on-primary px-gutter-xs py-gutter-xs font-label text-label-sm">[${String(c.citation_number).padStart(2, '0')}]</span>
              <span class="font-label text-label-sm text-on-surface-variant uppercase">${esc(c.source_type)}</span>
            </div>
            <span class="${scoreTone} px-gutter-xs py-gutter-xs font-label text-label-sm tabular-nums">${c.trust_score}% MATCH</span>
          </header>
          <div>
            <h3 class="font-headline text-label-lg text-on-surface">${esc(c.source_name)}</h3>
            <p class="font-label text-label-sm text-on-surface-variant">CHUNK ${c.chunk_index}/${c.total_chunks} · CATEGORY: ${esc(c.category.toUpperCase())}</p>
          </div>
          <blockquote class="border-l-2 border-accent pl-gutter-sm font-body text-body-md text-on-surface-variant bg-surface-container-low p-gutter-sm">
            ${esc(c.excerpt)}
          </blockquote>
          ${c.full_text.length > c.excerpt.length ? `
            <div>
              <button type="button" class="toggle-full-chunk font-label text-label-sm text-accent hover:underline">VIEW FULL CHUNK</button>
              <div hidden class="full-chunk-box mt-gutter-xs p-gutter-sm border border-outline-variant bg-surface-container-low font-body text-body-md text-on-surface whitespace-pre-wrap">${esc(c.full_text)}</div>
            </div>
          ` : ''}
        </article>
      `;
    }).join('');

    document.querySelectorAll('.toggle-full-chunk').forEach(btn => {
      btn.addEventListener('click', () => {
        const box = btn.nextElementSibling;
        if (!box) return;
        box.hidden = !box.hidden;
        btn.textContent = box.hidden ? 'VIEW FULL CHUNK' : 'HIDE FULL CHUNK';
      });
    });
  }

  async function executeRagQuery(question) {
    const q = (question || '').trim();
    if (!q) return;

    const submitBtn = document.getElementById('rag-submit-btn');
    const stream = document.getElementById('rag-results-stream');
    const origText = submitBtn.textContent;
    submitBtn.disabled = true;
    submitBtn.textContent = 'SEARCHING CHROMADB...';

    try {
      const payload = {
        question: q,
        top_k: Number(document.getElementById('rag-topk').value || 5),
        source_type: document.getElementById('rag-source-filter').value || 'all',
        provider: document.getElementById('rag-provider').value || 'local',
        model: document.getElementById('rag-model').value || null,
        api_key: document.getElementById('rag-api-key').value || null,
        base_url: document.getElementById('rag-base-url').value || null,
      };
      const result = await apiJson('/api/rag/query', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      renderCitationsPanel(result);

      const card = document.createElement('article');
      card.className = 'border border-outline-variant bg-surface p-gutter-lg flex flex-col gap-gutter-md';
      const warnHtml = result.warning
        ? `<div class="p-gutter-sm border border-warning bg-warning-container text-on-warning-container font-label text-label-sm">${esc(result.warning)}</div>`
        : '';
      const citeChips = (result.citations || []).map(c =>
        `<button type="button" data-cite-jump="${c.citation_number}" class="inline-cite-btn px-gutter-xs py-gutter-xs border border-outline-variant bg-surface-container-low font-label text-label-sm hover:border-accent">[${c.citation_number}] ${esc(c.source_name)} (${c.trust_score}%)</button>`
      ).join('');

      card.innerHTML = `
        <header class="flex flex-wrap items-center justify-between gap-gutter-sm border-b border-outline-variant pb-gutter-sm">
          <span class="font-label text-label-sm text-on-surface-variant">QUERY · ${esc(result.mode_used.toUpperCase())} · ${result.query_time_ms} MS</span>
          <span class="font-label text-label-sm text-accent">${(result.citations || []).length} VERIFIED CITATIONS</span>
        </header>
        <h3 class="font-headline text-headline-sm text-on-surface">${esc(result.question)}</h3>
        ${warnHtml}
        <div class="font-body text-body-lg text-on-surface leading-relaxed">${formatAnswerWithClickableCitations(result.answer)}</div>
        ${citeChips ? `<div class="pt-gutter-sm border-t border-outline-variant flex flex-wrap gap-gutter-xs">${citeChips}</div>` : ''}
      `;

      // Clear welcome placeholder on first answer
      if (stream.children.length === 1 && stream.firstElementChild.textContent.includes('READY · CHROMADB VECTOR RAG')) {
        stream.innerHTML = '';
      }
      stream.prepend(card);

      card.querySelectorAll('.inline-cite-btn').forEach(btn => {
        btn.addEventListener('click', () => {
          const target = document.getElementById(`citation-card-${btn.dataset.citeJump}`);
          if (!target) return;
          document.querySelectorAll('.citation-card').forEach(el => el.classList.remove('citation-highlight'));
          target.classList.add('citation-highlight');
          target.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        });
      });
    } catch (err) {
      const errCard = document.createElement('div');
      errCard.className = 'p-gutter-md border border-error bg-surface text-error font-body text-body-md';
      errCard.textContent = `RAG Error: ${err.message}`;
      stream.prepend(errCard);
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = origText;
    }
  }

  // ---------- Ingestion Forms ----------
  function showIngestFeedback(msg, tone = 'success') {
    const el = document.getElementById('ingest-feedback');
    el.hidden = false;
    el.textContent = msg;
    el.className = 'px-gutter-lg py-gutter-md border-b border-outline-variant font-label text-label-md ' + (
      tone === 'error'
        ? 'bg-surface text-error'
        : 'bg-success-container text-on-success-container'
    );
  }

  function switchIngestTab(tabName) {
    ['file', 'text', 'catalog'].forEach(t => {
      const form = document.getElementById(`ingest-${t}-form`);
      if (form) form.hidden = t !== tabName;
    });
    document.querySelectorAll('.ingest-tab-btn').forEach(btn => {
      const active = btn.dataset.ingestTab === tabName;
      btn.classList.toggle('bg-surface-container-low', active);
      btn.classList.toggle('text-on-surface', active);
      btn.classList.toggle('text-on-surface-variant', !active);
    });
  }

  // ---------- Wire Events ----------
  function initEvents() {
    document.querySelectorAll('.view-tab-btn').forEach(btn => {
      btn.addEventListener('click', () => switchView(btn.dataset.viewTab));
    });

    document.getElementById('hero-ask-ai-btn').addEventListener('click', () => switchView('assistant'));
    document.getElementById('goto-upload-btn').addEventListener('click', () => switchView('mydata'));

    // Top search input: filters Discover live, Enter runs AI RAG query
    const searchInput = document.getElementById('search-input');
    searchInput.addEventListener('input', applyFilters);
    searchInput.addEventListener('keydown', e => {
      if (e.key === 'Enter' && searchInput.value.trim()) {
        e.preventDefault();
        const q = searchInput.value.trim();
        document.getElementById('rag-question-input').value = q;
        switchView('assistant');
        executeRagQuery(q);
      }
    });

    // Quick ask strip on Discover
    document.getElementById('quick-ask-form').addEventListener('submit', e => {
      e.preventDefault();
      const q = document.getElementById('quick-ask-input').value.trim();
      if (!q) return;
      document.getElementById('rag-question-input').value = q;
      switchView('assistant');
      executeRagQuery(q);
    });

    // Filter checkboxes & clear
    document.querySelectorAll('.filter-checkbox').forEach(cb => cb.addEventListener('change', applyFilters));
    const clearAll = () => {
      searchInput.value = '';
      document.querySelectorAll('.filter-checkbox').forEach(cb => { cb.checked = false; });
      applyFilters();
    };
    document.getElementById('clear-filters').addEventListener('click', clearAll);
    document.getElementById('reset-filters-top').addEventListener('click', clearAll);

    // Expand all courier logs
    document.getElementById('track-all-btn').addEventListener('click', () => {
      state.expandedLogs = !state.expandedLogs;
      document.querySelectorAll('.route-log-box').forEach(b => { b.hidden = !state.expandedLogs; });
      document.querySelectorAll('.toggle-route-btn span').forEach(s => {
        s.textContent = state.expandedLogs ? 'Hide Log' : 'Courier Log';
      });
      const label = document.querySelector('#track-all-btn span:last-child');
      if (label) label.textContent = state.expandedLogs ? 'Collapse Courier Logs' : 'Expand All Courier Logs';
    });

    // AI Assistant controls
    document.getElementById('toggle-ai-settings').addEventListener('click', () => {
      const panel = document.getElementById('ai-settings-panel');
      panel.hidden = !panel.hidden;
    });
    document.getElementById('rag-query-form').addEventListener('submit', e => {
      e.preventDefault();
      executeRagQuery(document.getElementById('rag-question-input').value);
    });
    document.querySelectorAll('.sample-q-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        document.getElementById('rag-question-input').value = btn.textContent.trim();
        executeRagQuery(btn.textContent.trim());
      });
    });

    // My Data studio tabs
    document.querySelectorAll('.ingest-tab-btn').forEach(btn => {
      btn.addEventListener('click', () => switchIngestTab(btn.dataset.ingestTab));
    });

    const mcpUrlEl = document.getElementById('mcp-endpoint-url');
    const copyMcpBtn = document.getElementById('copy-mcp-url-btn');
    if (mcpUrlEl) {
      mcpUrlEl.textContent = `${window.location.origin}/mcp`;
    }
    if (copyMcpBtn && mcpUrlEl) {
      copyMcpBtn.addEventListener('click', () => {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(mcpUrlEl.textContent).catch(() => {});
        }
        const span = copyMcpBtn.querySelector('span');
        if (!span) return;
        const orig = span.textContent;
        span.textContent = 'COPIED ✓';
        setTimeout(() => { span.textContent = orig; }, 1400);
      });
    }

    // Upload file form
    document.getElementById('ingest-file-form').addEventListener('submit', async e => {
      e.preventDefault();
      const fileEl = document.getElementById('file-upload-input');
      if (!fileEl.files || !fileEl.files[0]) return;
      const fd = new FormData();
      fd.append('file', fileEl.files[0]);
      const title = document.getElementById('file-title-input').value.trim();
      const category = document.getElementById('file-category-input').value.trim() || 'custom';
      if (title) fd.append('title', title);
      fd.append('category', category);

      try {
        const res = await apiJson('/api/ingest/file', { method: 'POST', body: fd });
        updateStatsUi(res.stats);
        showIngestFeedback(`Indexed "${res.source_name}" (${res.chunks_indexed} chunks, ${res.characters_extracted} chars) into ChromaDB.`);
        e.target.reset();
        document.getElementById('file-category-input').value = 'custom';
        await loadSources();
      } catch (err) {
        showIngestFeedback(err.message, 'error');
      }
    });

    // Paste text form
    document.getElementById('ingest-text-form').addEventListener('submit', async e => {
      e.preventDefault();
      try {
        const res = await apiJson('/api/ingest/text', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            title: document.getElementById('text-title-input').value,
            category: document.getElementById('text-category-input').value || 'custom',
            text: document.getElementById('text-body-input').value,
          }),
        });
        updateStatsUi(res.stats);
        showIngestFeedback(`Indexed "${res.source_name}" (${res.chunks_indexed} chunks) into ChromaDB.`);
        e.target.reset();
        document.getElementById('text-category-input').value = 'custom';
        await loadSources();
      } catch (err) {
        showIngestFeedback(err.message, 'error');
      }
    });

    // Add structured catalog item form
    document.getElementById('ingest-catalog-form').addEventListener('submit', async e => {
      e.preventDefault();
      const origRaw = document.getElementById('cat-orig-price').value;
      try {
        const res = await apiJson('/api/catalog/item', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            brand: document.getElementById('cat-brand').value,
            name: document.getElementById('cat-name').value,
            category: document.getElementById('cat-category').value,
            offer_type: document.getElementById('cat-offer-type').value,
            offer_badge: document.getElementById('cat-badge').value,
            promo_code: document.getElementById('cat-code').value,
            delivery_speed: document.getElementById('cat-speed').value,
            price: Number(document.getElementById('cat-price').value),
            original_price: origRaw ? Number(origRaw) : null,
            offer_summary: document.getElementById('cat-summary').value,
            notes: document.getElementById('cat-notes').value,
          }),
        });
        showIngestFeedback(`Added ${res.item.brand} — ${res.item.name} to Discover catalog and indexed in ChromaDB!`);
        e.target.reset();
        await Promise.all([loadCatalog(), loadSources()]);
      } catch (err) {
        showIngestFeedback(err.message, 'error');
      }
    });

    // Reseed button
    document.getElementById('reseed-btn').addEventListener('click', async () => {
      try {
        const res = await apiJson('/api/sources/reseed', { method: 'POST' });
        updateStatsUi(res.stats);
        showIngestFeedback(`Re-indexed ${res.chunks_indexed} default catalog/delivery/policy chunks in ChromaDB.`);
        await Promise.all([loadSources(), loadCatalog()]);
      } catch (err) {
        showIngestFeedback(err.message, 'error');
      }
    });
  }

  // ---------- Boot ----------
  document.addEventListener('DOMContentLoaded', async () => {
    initEvents();
    await Promise.all([loadCatalog(), loadHealth()]);
  });
})();
