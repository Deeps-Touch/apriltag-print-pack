/* AprilTag.print — filter, select, merge PDFs, zip downloads. No server needed. */
(() => {
  'use strict';

  const DATA = window.APRILTAG_DATA;
  if (!DATA || !Array.isArray(DATA.items)) {
    document.getElementById('grid').innerHTML = '<p style="padding:20px">数据文件 data/sheets.js 加载失败。请从 GitHub Pages 访问，或检查 docs/data/sheets.js 是否存在。</p>';
    return;
  }

  const ITEMS = DATA.items;
  const BY_UID = new Map(ITEMS.map(it => [it.uid, it]));
  const state = {
    paper: 'all',
    kind: 'all',
    query: '',
    selected: new Set(),
    visible: [],
    busy: false,
  };

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const grid = $('#grid');
  const search = $('#search');
  const clearSearch = $('#clearSearch');
  const empty = $('#empty');
  const visibleCount = $('#visibleCount');
  const filterHint = $('#filterHint');
  const btnSelectAll = $('#btnSelectAll');
  const btnClearSel = $('#btnClearSel');
  const btnDownloadFiltered = $('#btnDownloadFiltered');
  const btnMerge = $('#btnMerge');
  const btnZip = $('#btnZip');
  const btnDockClear = $('#btnDockClear');
  const dock = $('#dock');
  const dockStatus = $('#dockStatus');
  const selCount = $('#selCount');
  const selMeta = $('#selMeta');
  const toastEl = $('#toast');
  let toastTimer = null;

  const PAPER_LABEL = { all: '全部纸张', A3: 'A3', A4: 'A4' };
  const KIND_LABEL = { all: '全部类型', bw_single: '黑白单码', bw_cut: '黑白小码拼版', color: '彩色校准板' };

  /* ---------------- utils ---------------- */
  function norm(s) {
    return String(s || '').normalize('NFKC').toLowerCase();
  }

  function canonToken(token) {
    let s = norm(token).replace(/[－—_]/g, '-').replace(/\s+/g, '');
    let m;
    if ((m = s.match(/^a3-?(\d{1,2})$/))) return 'a3-' + String(Number(m[1])).padStart(2, '0');
    if ((m = s.match(/^a4-?s-?(\d{1,2})(?:-?(\d{1,2}))?$/))) {
      const base = 'a4-s' + String(Number(m[1])).padStart(2, '0');
      return m[2] ? base + '-' + String(Number(m[2])).padStart(2, '0') : base;
    }
    if ((m = s.match(/^s-?(\d{1,2})(?:-?(\d{1,2}))?$/))) {
      const base = 'a4-s' + String(Number(m[1])).padStart(2, '0');
      return m[2] ? base + '-' + String(Number(m[2])).padStart(2, '0') : base;
    }
    if ((m = s.match(/^a4-?(\d{1,2})$/))) return 'a4-' + String(Number(m[1])).padStart(2, '0');
    return '';
  }

  function matches(it) {
    if (state.paper !== 'all' && it.paper !== state.paper) return false;
    if (state.kind !== 'all' && it.kind !== state.kind) return false;
    const q = norm(state.query).trim();
    if (!q) return true;
    const tokens = q.split(/\s+/).filter(Boolean);
    const words = it.search.split(/\s+/);
    return tokens.every(tok => {
      if (/^[a-z0-9#_-]+$/.test(tok)) {
        // Latin / code / number token: match whole words, not substrings of another code
        // (so A301 matches A3-01, not CC-A3-01).
        if (words.includes(tok)) return true;
        const c = canonToken(tok);
        if (c && (words.includes(c) || words.includes(c.replace(/-/g, '')))) return true;
        if (tok.length >= 3 && words.some(w => w.startsWith(tok))) return true;
        return false;
      }
      // CJK token: substring is intended (e.g. 祥子 inside 丰川祥子, 母鸡卡 alias, 中红 patch)
      return it.search.includes(tok);
    });
  }

  function escapeHtml(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function toast(msg, isError = false) {
    toastEl.textContent = msg;
    toastEl.classList.toggle('is-error', !!isError);
    toastEl.classList.add('is-show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove('is-show'), isError ? 5200 : 2800);
  }

  function selectedItems() {
    return ITEMS.filter(it => state.selected.has(it.uid));
  }

  function visibleItems() {
    return state.visible;
  }

  /* ---------------- card markup ---------------- */
  function cardHTML(it) {
    const checked = state.selected.has(it.uid);
    const isColor = it.kind === 'color';
    const subtitle = it.subtitle && !isColor ? `<span>/ ${escapeHtml(it.subtitle)}</span>` : '';
    return `
      <article class="card${checked ? ' is-selected' : ''}${isColor ? ' is-color' : ''}" data-uid="${escapeHtml(it.uid)}" tabindex="0" aria-label="${escapeHtml(it.code)} ${escapeHtml(it.title)}">
        <div class="thumb-wrap">
          <img class="thumb-img" src="${escapeHtml(it.thumb)}" alt="${escapeHtml(it.code)} ${escapeHtml(it.title)} 页面预览" loading="lazy" decoding="async">
          <span class="paper-badge">${escapeHtml(it.paper)}</span>
          <span class="kind-badge">${escapeHtml(it.categoryLabel)}</span>
          <label class="check" title="选择这张纸">
            <input type="checkbox" data-check="${escapeHtml(it.uid)}" ${checked ? 'checked' : ''} aria-label="选择 ${escapeHtml(it.code)} ${escapeHtml(it.title)}">
            <span class="check-ui"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg></span>
          </label>
        </div>
        <div class="card-body">
          <div class="code-row">
            <span class="code">${escapeHtml(it.code)}</span>
            <span class="id-chip">${escapeHtml(it.idLabel)}</span>
          </div>
          <h3>${escapeHtml(it.title)}${subtitle}</h3>
          <p class="work">${escapeHtml(it.work)}</p>
          <p class="meta">${escapeHtml(it.desc)}</p>
          <div class="card-actions">
            <a class="mini-link" href="${escapeHtml(it.pdf)}" target="_blank" rel="noopener">预览 PDF ↗</a>
            <a class="mini-link" href="${escapeHtml(it.pdf)}" download="${escapeHtml(it.code)}.pdf">下载单页 ↓</a>
          </div>
        </div>
      </article>`;
  }

  function renderGrid() {
    grid.innerHTML = ITEMS.map(cardHTML).join('');
    // Card click (anywhere except links, buttons, checkbox/label) toggles selection.
    grid.addEventListener('click', (e) => {
      const interactive = e.target.closest('a, button, input, label');
      if (interactive) return;
      const card = e.target.closest('.card');
      if (card) toggleSelect(card.dataset.uid);
    });
    grid.addEventListener('change', (e) => {
      const box = e.target.closest('input[data-check]');
      if (!box) return;
      setSelected(box.dataset.check, box.checked);
    });
    grid.addEventListener('keydown', (e) => {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      if (e.target.classList && e.target.classList.contains('card')) {
        e.preventDefault();
        toggleSelect(e.target.dataset.uid);
      }
    });
  }

  /* ---------------- selection ---------------- */
  function setSelected(uid, on) {
    if (!BY_UID.has(uid)) return;
    if (on) state.selected.add(uid); else state.selected.delete(uid);
    const card = grid.querySelector(`.card[data-uid="${cssEscape(uid)}"]`);
    if (card) {
      card.classList.toggle('is-selected', on);
      const box = card.querySelector('input[data-check]');
      if (box) box.checked = on;
    }
    updateDock();
    updateToolbar();
  }

  function toggleSelect(uid) {
    setSelected(uid, !state.selected.has(uid));
  }

  function cssEscape(s) {
    if (window.CSS && CSS.escape) return CSS.escape(s);
    return String(s).replace(/["\\]/g, '\\$&');
  }

  /* ---------------- filters ---------------- */
  function exactCodeMatches(q) {
    const c = canonToken(String(q || '').trim());
    if (!c) return [];
    return ITEMS.filter(it => it.code.toLowerCase() === c ||
      (Array.isArray(it.subCodes) && it.subCodes.some(sc => sc.toLowerCase() === c)));
  }

  function applyFilters(options = {}) {
    state.query = search.value || '';
    const exact = exactCodeMatches(state.query);
    state.visible = (exact.length ? exact.filter(matches) : ITEMS.filter(matches));
    let firstVisible = null;
    for (const card of $$('.card', grid)) {
      const show = state.visible.some(it => it.uid === card.dataset.uid);
      card.hidden = !show;
      if (show && !firstVisible) firstVisible = card;
    }
    visibleCount.textContent = String(state.visible.length);
    const parts = [];
    if (state.paper !== 'all') parts.push(PAPER_LABEL[state.paper]);
    if (state.kind !== 'all') parts.push(KIND_LABEL[state.kind]);
    if (state.query.trim()) parts.push(`搜索“${state.query.trim()}”`);
    filterHint.textContent = parts.length ? '· ' + parts.join(' · ') : '';
    empty.hidden = state.visible.length !== 0;
    clearSearch.hidden = !state.query;
    syncControls();
    updateToolbar();
    updateURL();
    if (options.scroll && state.visible.length) {
      // Keep scroll stable; filters are already at the top of the library.
    }
  }

  function syncControls() {
    $$('.chip[data-paper]').forEach(b => b.classList.toggle('is-active', b.dataset.paper === state.paper));
    $$('.chip[data-kind]').forEach(b => b.classList.toggle('is-active', b.dataset.kind === state.kind));
    if (search.value !== state.query) search.value = state.query;
  }

  function setPaper(p) {
    state.paper = p;
    applyFilters();
  }

  function setKind(k) {
    state.kind = k;
    applyFilters();
  }

  function setQuery(q, scroll = false) {
    search.value = q;
    state.query = q;
    applyFilters();
    if (scroll) {
      const lib = document.getElementById('library');
      if (lib) window.scrollTo({ top: lib.offsetTop - 12, behavior: 'smooth' });
    }
  }

  function resetAll() {
    state.paper = 'all';
    state.kind = 'all';
    search.value = '';
    state.query = '';
    applyFilters();
  }

  function updateURL() {
    try {
      const p = new URLSearchParams();
      if (state.paper !== 'all') p.set('paper', state.paper);
      if (state.kind !== 'all') p.set('kind', state.kind);
      if (state.query.trim()) p.set('q', state.query.trim());
      const qs = p.toString();
      const url = location.pathname + (qs ? '?' + qs : '') + location.hash;
      history.replaceState(null, '', url);
    } catch (_) { /* file:// may reject replaceState; ignore */ }
  }

  /* ---------------- UI state ---------------- */
  function updateToolbar() {
    const vis = state.visible;
    const allSel = vis.length > 0 && vis.every(it => state.selected.has(it.uid));
    btnSelectAll.textContent = allSel ? '取消全选当前' : '全选当前';
    btnSelectAll.disabled = state.busy || vis.length === 0;
    btnClearSel.disabled = state.busy || state.selected.size === 0;
    btnDownloadFiltered.disabled = state.busy || vis.length === 0;
    btnDownloadFiltered.innerHTML = state.busy ? '处理中…' : '下载当前筛选 · 合并 PDF <span aria-hidden="true">↓</span>';
  }

  function updateDock() {
    const items = selectedItems();
    const n = items.length;
    const kb = items.reduce((sum, it) => sum + (it.kb || 0), 0);
    selCount.textContent = String(n);
    if (n === 0) {
      selMeta.textContent = '勾选纸页后合并下载';
    } else {
      const papers = new Set(items.map(it => it.paper));
      selMeta.textContent = `约 ${(kb / 1024).toFixed(2)} MB${papers.size > 1 ? ' · 含 A3+A4，合并后按页选纸' : ''}`;
    }
    const disabled = state.busy || n === 0;
    btnMerge.disabled = disabled;
    btnZip.disabled = disabled;
    btnDockClear.disabled = disabled;
  }

  function setBusy(busy, status = '') {
    state.busy = busy;
    dock.classList.toggle('is-busy', busy);
    dockStatus.hidden = !busy;
    dockStatus.textContent = status;
    updateDock();
    updateToolbar();
  }

  /* ---------------- downloads ---------------- */
  function fetchPdf(item) {
    return fetch(item.pdf, { cache: 'force-cache' }).then(res => {
      if (!res.ok) throw new Error(`${item.code}: HTTP ${res.status}`);
      return res.arrayBuffer();
    });
  }

  function saveBlob(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 15000);
  }

  function filterLabel() {
    const p = state.paper === 'all' ? '全部' : state.paper;
    const k = state.kind === 'all' ? '全部' : KIND_LABEL[state.kind];
    const q = state.query.trim();
    let label = `${p}_${k}`;
    if (q) label += '_' + q.replace(/[\s/\\:*?"<>|]+/g, '-').slice(0, 18);
    return label || '全部';
  }

  async function downloadMerged(items, baseName) {
    if (state.busy || !items.length) return;
    if (!window.PDFLib || !window.PDFLib.PDFDocument) {
      toast('PDF 合并库加载失败，请直接下载单页或整包 ZIP', true);
      return;
    }
    setBusy(true, `准备合并 ${items.length} 页…`);
    try {
      const { PDFDocument } = window.PDFLib;
      const out = await PDFDocument.create();
      out.setTitle(`AprilTag selection - ${baseName}`);
      out.setCreator('AprilTag.print library');
      out.setProducer('pdf-lib');
      for (let i = 0; i < items.length; i++) {
        const it = items[i];
        setBusy(true, `正在合并 ${i + 1} / ${items.length} · ${it.code}`);
        const buf = await fetchPdf(it);
        const src = await PDFDocument.load(buf);
        const pages = await out.copyPages(src, src.getPageIndices());
        for (const page of pages) out.addPage(page);
        if (i % 4 === 3) await new Promise(r => setTimeout(r, 0));
      }
      setBusy(true, '正在写入 PDF…');
      const bytes = await out.save();
      saveBlob(new Blob([bytes], { type: 'application/pdf' }), `${baseName}.pdf`);
      toast(`已合并 ${items.length} 页 → ${baseName}.pdf`);
    } catch (err) {
      console.error(err);
      toast('合并失败：' + (err && err.message ? err.message : '未知错误'), true);
    } finally {
      setBusy(false);
    }
  }

  async function downloadZip(items, baseName) {
    if (state.busy || !items.length) return;
    if (!window.JSZip) {
      toast('ZIP 打包库加载失败，请直接下载单页或整包 ZIP', true);
      return;
    }
    setBusy(true, `准备打包 ${items.length} 个单页 PDF…`);
    try {
      const zip = new JSZip();
      for (let i = 0; i < items.length; i++) {
        const it = items[i];
        setBusy(true, `正在打包 ${i + 1} / ${items.length} · ${it.code}`);
        const buf = await fetchPdf(it);
        zip.file(`${it.code}.pdf`, buf);
        if (i % 4 === 3) await new Promise(r => setTimeout(r, 0));
      }
      setBusy(true, '正在生成 ZIP…');
      const blob = await zip.generateAsync({ type: 'blob', compression: 'STORE' }, meta => {
        setBusy(true, `正在生成 ZIP… ${Math.round(meta.percent)}%`);
      });
      saveBlob(blob, `${baseName}.zip`);
      toast(`已打包 ${items.length} 个 PDF → ${baseName}.zip`);
    } catch (err) {
      console.error(err);
      toast('打包失败：' + (err && err.message ? err.message : '未知错误'), true);
    } finally {
      setBusy(false);
    }
  }

  /* ---------------- events ---------------- */
  $$('.chip[data-paper]').forEach(btn => btn.addEventListener('click', () => setPaper(btn.dataset.paper)));
  $$('.chip[data-kind]').forEach(btn => btn.addEventListener('click', () => setKind(btn.dataset.kind)));

  let searchTimer = null;
  search.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => { state.query = search.value; applyFilters(); }, 90);
  });
  search.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      search.value = '';
      state.query = '';
      applyFilters();
    }
    if (e.key === 'Enter') {
      clearTimeout(searchTimer);
      state.query = search.value;
      applyFilters();
      const first = state.visible[0];
      if (first) {
        setSelected(first.uid, true);
        toast(`已选中首个结果：${first.code} ${first.title}`);
      }
    }
  });
  clearSearch.addEventListener('click', () => {
    search.value = '';
    state.query = '';
    applyFilters();
    search.focus();
  });
  $('#btnResetAll').addEventListener('click', resetAll);

  $$('.try-chip').forEach(btn => btn.addEventListener('click', () => {
    state.paper = 'all';
    state.kind = 'all';
    search.value = btn.dataset.try;
    state.query = btn.dataset.try;
    applyFilters();
    document.getElementById('library').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }));

  const QUICK = {
    reset: () => resetAll(),
    a3: () => { state.paper = 'A3'; state.kind = 'all'; search.value = ''; state.query = ''; applyFilters(); },
    a4: () => { state.paper = 'A4'; state.kind = 'all'; search.value = ''; state.query = ''; applyFilters(); },
    mono: () => { state.paper = 'all'; state.kind = 'all'; search.value = '黑白'; state.query = '黑白'; applyFilters(); },
    color: () => { state.paper = 'all'; state.kind = 'color'; search.value = ''; state.query = ''; applyFilters(); },
    cut: () => { state.paper = 'A4'; state.kind = 'bw_cut'; search.value = ''; state.query = ''; applyFilters(); },
    mujica: () => { state.paper = 'all'; state.kind = 'all'; search.value = 'mujica'; state.query = 'mujica'; applyFilters(); },
  };
  $$('.quick-chip').forEach(btn => btn.addEventListener('click', () => {
    const fn = QUICK[btn.dataset.quick];
    if (fn) fn();
  }));

  btnSelectAll.addEventListener('click', () => {
    if (state.busy) return;
    const vis = state.visible;
    const allSel = vis.length > 0 && vis.every(it => state.selected.has(it.uid));
    for (const it of vis) {
      if (allSel) state.selected.delete(it.uid); else state.selected.add(it.uid);
    }
    // update cards in one pass
    for (const it of vis) {
      const card = grid.querySelector(`.card[data-uid="${cssEscape(it.uid)}"]`);
      if (card) {
        card.classList.toggle('is-selected', state.selected.has(it.uid));
        const box = card.querySelector('input[data-check]');
        if (box) box.checked = state.selected.has(it.uid);
      }
    }
    updateDock();
    updateToolbar();
    toast(allSel ? `已取消当前 ${vis.length} 张` : `已选当前 ${vis.length} 张`);
  });

  btnClearSel.addEventListener('click', clearSelection);
  btnDockClear.addEventListener('click', clearSelection);
  function clearSelection() {
    if (state.busy) return;
    state.selected.clear();
    for (const card of $$('.card', grid)) {
      card.classList.remove('is-selected');
      const box = card.querySelector('input[data-check]');
      if (box) box.checked = false;
    }
    updateDock();
    updateToolbar();
  }

  btnDownloadFiltered.addEventListener('click', () => {
    const items = visibleItems();
    if (!items.length) return;
    downloadMerged(items, `AprilTag_${filterLabel()}_${items.length}张`);
  });
  btnMerge.addEventListener('click', () => {
    const items = selectedItems();
    if (!items.length) return;
    downloadMerged(items, `AprilTag_已选_${items.length}张`);
  });
  btnZip.addEventListener('click', () => {
    const items = selectedItems();
    if (!items.length) return;
    downloadZip(items, `AprilTag_已选_${items.length}张`);
  });

  /* ---------------- init ---------------- */
  function initFromURL() {
    const p = new URLSearchParams(location.search);
    const paper = p.get('paper');
    const kind = p.get('kind');
    if (paper === 'A3' || paper === 'A4') state.paper = paper;
    if (kind && ['bw_single', 'bw_cut', 'color'].includes(kind)) state.kind = kind;
    if (p.get('q')) {
      state.query = p.get('q');
      search.value = state.query;
    }
    // optional deep link: ?select=A3-01,CC-A3-01
    const sel = p.get('select');
    if (sel) {
      for (const code of sel.split(',')) {
        const hit = ITEMS.find(it => it.code.toLowerCase() === code.trim().toLowerCase());
        if (hit) state.selected.add(hit.uid);
      }
    }
  }

  function fillChipCounts() {
    const count = (pred) => ITEMS.filter(pred).length;
    const map = {
      paper: { all: count(() => true), A3: count(it => it.paper === 'A3'), A4: count(it => it.paper === 'A4') },
      kind: {
        all: count(() => true),
        bw_single: count(it => it.kind === 'bw_single'),
        bw_cut: count(it => it.kind === 'bw_cut'),
        color: count(it => it.kind === 'color'),
      },
    };
    $$('.chip[data-paper]').forEach(b => { const c = b.querySelector('.chip-count'); if (c) c.textContent = map.paper[b.dataset.paper]; });
    $$('.chip[data-kind]').forEach(b => { const c = b.querySelector('.chip-count'); if (c) c.textContent = map.kind[b.dataset.kind]; });
    const total = $('#totalBadge'); if (total) total.textContent = String(ITEMS.length);
  }

  initFromURL();
  fillChipCounts();
  renderGrid();
  for (const it of ITEMS) {
    if (state.selected.has(it.uid)) {
      const card = grid.querySelector(`.card[data-uid="${cssEscape(it.uid)}"]`);
      if (card) card.classList.add('is-selected');
    }
  }
  applyFilters();
  updateDock();
})();
