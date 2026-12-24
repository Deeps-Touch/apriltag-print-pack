/* Print-scale compensation calculator. No external dependencies. */
(() => {
  'use strict';
  const NOM = { a3: 200, a4: 140, small: 40 };
  const $ = (id) => document.getElementById(id);
  const els = {
    a3: $('inA3'), a4: $('inA4Single'), small: $('inA4Small'), inherit: $('inheritA4'),
    results: $('resultList'), warnings: $('warnings'), json: $('jsonOut'), ai: $('aiOut'),
    dl: $('btnDownload'), dl2: $('btnDownload2'), toast: $('toast'),
  };
  let lastJson = '';
  let timer = null;

  const fmt = (n, d = 2) => Number(n).toFixed(d);
  const pct = (s) => `${s >= 1 ? '+' : ''}${((s - 1) * 100).toFixed(2)}%`;
  const ratio = (s) => `×${s.toFixed(6)}`;

  function parse(id) {
    const raw = $(id).value.trim().replace(',', '.');
    if (!raw) return { state: 'empty', value: null };
    const n = Number(raw);
    if (!Number.isFinite(n) || n <= 0) return { state: 'invalid', value: null };
    return { state: 'ok', value: n };
  }

  function toast(msg, isError = false) {
    const t = els.toast;
    t.textContent = msg;
    t.classList.toggle('is-error', !!isError);
    t.classList.add('is-show');
    clearTimeout(timer);
    timer = setTimeout(() => t.classList.remove('is-show'), 2400);
  }

  async function copyText(text, okMsg) {
    try {
      await navigator.clipboard.writeText(text);
      toast(okMsg);
    } catch (_) {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand('copy'); toast(okMsg); }
      catch (e) { toast('复制失败，请手动全选复制', true); }
      ta.remove();
    }
  }

  function downloadJson() {
    if (!lastJson) return;
    const blob = new Blob([lastJson + '\n'], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'print_compensation.json';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
    toast('已下载 print_compensation.json');
  }

  function resultRow(label, nominal, state) {
    // state: {kind, scale, actualText}
    const { kind, scale } = state;
    let value, sub, cls = '';
    if (kind === 'empty') {
      value = `${nominal} mm`;
      sub = '未填写 · 按标称，不补偿';
      cls = 'is-muted';
    } else if (kind === 'invalid') {
      value = '—';
      sub = '输入无效，请填正数（mm）';
      cls = 'is-error';
    } else {
      const eff = nominal * scale;
      value = `${nominal} → ${fmt(eff, 2)} mm`;
      sub = `${ratio(scale)} · ${pct(scale)}${state.tail ? ' · ' + state.tail : ''}`;
      if (Math.abs(scale - 1) > 0.000001) cls = 'is-changed';
    }
    return `<div class="calc-result-row ${cls}">
      <div class="calc-result-name"><b>${label}</b><span>标称 ${nominal} mm</span></div>
      <div class="calc-result-value"><b>${value}</b><span>${sub}</span></div>
    </div>`;
  }

  function compute() {
    const a3 = parse('inA3'), a4 = parse('inA4Single'), small = parse('inA4Small');
    const inherit = els.inherit.checked;
    const errors = [];
    if (a3.state === 'invalid') errors.push('A3 实测值无效');
    if (a4.state === 'invalid') errors.push('A4 单码实测值无效');
    if (small.state === 'invalid') errors.push('A4 小码实测值无效');

    const sA3 = a3.state === 'ok' ? a3.value / NOM.a3 : 1;
    const sA4 = a4.state === 'ok' ? a4.value / NOM.a4 : 1;
    let sSmall = 1, smallKind = 'empty', smallTail = '';
    if (small.state === 'ok') {
      sSmall = small.value / NOM.small;
      smallKind = 'measured';
    } else if (a4.state === 'ok' && inherit) {
      sSmall = sA4;
      smallKind = 'inherited';
      smallTail = '沿用 A4 单码';
    } else if (a4.state === 'ok' && !inherit) {
      sSmall = 1;
      smallKind = 'empty';
      smallTail = '已关闭沿用，保持标称';
    }
    const any = a3.state === 'ok' || a4.state === 'ok' || small.state === 'ok';

    // ---- JSON ----
    const noteBits = [];
    if (a3.state === 'ok') noteBits.push(`A3 nominal 200 mm -> measured ${a3.value} mm (scale ${(a3.value / NOM.a3).toFixed(6)})`);
    if (a4.state === 'ok') noteBits.push(`A4 single nominal 140 mm -> measured ${a4.value} mm (scale ${(a4.value / NOM.a4).toFixed(6)})`);
    if (small.state === 'ok') noteBits.push(`A4 small nominal 40 mm -> measured ${small.value} mm (scale ${(small.value / NOM.small).toFixed(6)})`);
    const cfg = {
      schema: 'print_compensation/v1',
      enabled: !!any,
      note: any ? noteBits.join('; ') : '默认不启用。整批打印偏大/偏小时，填入实测黑边后自动生成补偿。',
      paper: {},
      group_overrides: {},
      tag_overrides: {},
    };
    if (a3.state === 'ok') cfg.paper.A3 = { scale: +(a3.value / NOM.a3).toFixed(8), sx: +(a3.value / NOM.a3).toFixed(8), sy: +(a3.value / NOM.a3).toFixed(8), source: `nominal 200 mm -> measured ${a3.value} mm` };
    if (a4.state === 'ok') cfg.paper.A4 = { scale: +(a4.value / NOM.a4).toFixed(8), sx: +(a4.value / NOM.a4).toFixed(8), sy: +(a4.value / NOM.a4).toFixed(8), source: `nominal 140 mm -> measured ${a4.value} mm` };
    if (small.state === 'ok') {
      cfg.group_overrides['A4小码'] = { scale: +(small.value / NOM.small).toFixed(8), sx: +(small.value / NOM.small).toFixed(8), sy: +(small.value / NOM.small).toFixed(8), source: `nominal 40 mm -> measured ${small.value} mm` };
    } else if (a4.state === 'ok' && !inherit) {
      // A4 paper is scaled, but the user explicitly says small tags were not measured and should NOT inherit.
      cfg.group_overrides['A4小码'] = { scale: 1.0, sx: 1.0, sy: 1.0, source: 'not measured; explicitly excluded from A4 paper scale' };
    }
    lastJson = JSON.stringify(cfg, null, 2);

    // ---- results ----
    els.results.innerHTML = [
      resultRow('A3 黑白', 200, { kind: a3.state, scale: sA3, tail: a3.state === 'ok' ? `实测 ${a3.value} mm` : '' }),
      resultRow('A4 黑白单码', 140, { kind: a4.state, scale: sA4, tail: a4.state === 'ok' ? `实测 ${a4.value} mm` : '' }),
      resultRow('A4 可裁剪小码', 40, { kind: smallKind === 'inherited' ? 'ok' : smallKind, scale: sSmall, tail: smallKind === 'inherited' ? smallTail : (small.state === 'ok' ? `实测 ${small.value} mm` : smallTail) }),
    ].join('');

    // ---- warnings ----
    const warns = [];
    if (errors.length) warns.push({ level: 'error', text: errors.join('；') + '。' });
    if (!any && !errors.length) warns.push({ level: 'info', text: '还没有填实测值：当前输出是“未启用”，不会改变任何尺寸；所有 Tag 继续按标称 200 / 140 / 40 mm 使用。' });
    const vals = [['A3', sA3, a3.state === 'ok'], ['A4 单码', sA4, a4.state === 'ok']];
    if (smallKind === 'measured') vals.push(['A4 小码', sSmall, true]);
    for (const [label, s, active] of vals) {
      if (!active) continue;
      const dev = Math.abs(s - 1);
      if (dev > 0.02 + 1e-9) warns.push({ level: 'error', text: `${label} 偏差 ${(dev * 100).toFixed(2)}% 偏大：优先检查打印设置或重印，不建议靠补偿硬拉。当前 JSON 仍按你填的值生成。` });
      else if (dev > 0.01 + 1e-9) warns.push({ level: 'warn', text: `${label} 偏差 ${(dev * 100).toFixed(2)}%：可以补偿，但建议顺便检查打印驱动是不是开了“适应页面”。` });
    }
    if (a4.state === 'ok' && small.state === 'ok') {
      const d = Math.abs(sA4 - sSmall);
      if (d > 0.002) warns.push({ level: 'warn', text: `A4 单码和小码的比例相差 ${(d * 100).toFixed(2)}%：已分别写入 paper.A4 和 group_overrides.A4小码，以各自实测为准。` });
    }
    els.warnings.hidden = warns.length === 0;
    els.warnings.innerHTML = warns.map(w => `<div class="calc-warning ${w.level}">${w.text}</div>`).join('');

    // ---- AI text ----
    const lines = [];
    if (!any) {
      lines.push('打印尺寸补偿：未填写实测值，按标称黑边使用（A3 200 mm / A4 单码 140 mm / A4 小码 40 mm），不要自行假设缩放。');
    } else {
      lines.push('打印尺寸补偿说明（整批打印缩放，请应用）：');
      if (a3.state === 'ok') lines.push(`- A3 黑白：标称黑边 200 mm，实测 ${a3.value} mm → 比例 ${(a3.value / 200).toFixed(6)}；有效黑边 ${fmt(a3.value, 2)} mm。`);
      if (a4.state === 'ok') lines.push(`- A4 单码：标称黑边 140 mm，实测 ${a4.value} mm → 比例 ${(a4.value / 140).toFixed(6)}；有效黑边 ${fmt(a4.value, 2)} mm。`);
      if (small.state === 'ok') lines.push(`- A4 小码：标称黑边 40 mm，实测 ${small.value} mm → 比例 ${(small.value / 40).toFixed(6)}；有效黑边 ${fmt(small.value, 2)} mm。`);
      else if (a4.state === 'ok' && inherit) lines.push(`- A4 小码：未单独测量，沿用 A4 单码比例 ${(a4.value / 140).toFixed(6)}；有效黑边 ${fmt(40 * a4.value / 140, 2)} mm。`);
      else if (a4.state === 'ok' && !inherit) lines.push('- A4 小码：未测量，且不沿用 A4 单码比例，仍按 40 mm 标称使用。');
      lines.push('规则：只对“打印出来的物理尺寸”应用这个比例（Tag 黑边、白边、页内排版）；墙面实测距离/坐标不要乘这个比例；色板采样不需要缩放（透视校正按相对锚点）。');
      lines.push('配置：已生成 manifest/print_compensation.json；工具默认读取它。若文件不存在或 enabled=false，请回退到标称尺寸 200 / 140 / 40 mm。单张异常/非等比时用 tag_overrides 的 sx/sy。');
    }
    els.ai.textContent = lines.join('\n');

    // ---- outputs ----
    els.json.textContent = lastJson;
    const disabled = errors.length > 0;
    els.dl.disabled = disabled;
    els.dl2.disabled = disabled;
    return { disabled };
  }

  function update() { compute(); }

  ['inA3', 'inA4Single', 'inA4Small', 'inheritA4'].forEach(id => {
    $(id).addEventListener('input', update);
    $(id).addEventListener('change', update);
  });
  $('btnExample').addEventListener('click', () => {
    els.a3.value = '198.5'; els.a4.value = '139.2'; els.small.value = '39.7'; els.inherit.checked = true; update(); toast('已填入示例：198.5 / 139.2 / 39.7 mm');
  });
  $('btnClear').addEventListener('click', () => {
    els.a3.value = ''; els.a4.value = ''; els.small.value = ''; els.inherit.checked = true; update(); toast('已清空，恢复为未启用');
  });
  $('btnCalc').addEventListener('click', () => { update(); document.querySelector('.calc-summary').scrollIntoView({ behavior: 'smooth', block: 'center' }); });
  $('btnDownload').addEventListener('click', downloadJson);
  $('btnDownload2').addEventListener('click', downloadJson);
  $('btnCopyJson').addEventListener('click', () => copyText(lastJson, '已复制 print_compensation.json'));
  $('btnCopyAi').addEventListener('click', () => copyText(els.ai.textContent, '已复制给 AI 的话'));
  update();
})();
