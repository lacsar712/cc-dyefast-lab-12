/* 色牢度染厂台 · cards（出厂色卡：联读齐套灯 + 封样闸） */
(function () {
  DF.bindPage({
    active: 'cards',
    apiBase: '/api/cards',
    preferredKeys: ['id', 'card_no', 'lot_no', 'grade_no', 'status', 'note'],
    formMap: {},
  });

  function renderLamp(lamp) {
    const box = document.getElementById('seal-lamp-box');
    if (!box) return;
    const tone = lamp.lamp === 'green' ? 'lamp-green' : 'lamp-red';
    const text = lamp.lamp === 'green' ? '可封样（齐套）' : '禁封';
    const reasons = (lamp.reasons || []).length
      ? '<ul class="lamp-reasons">' + lamp.reasons.map((r) => `<li>${DF.esc(r)}</li>`).join('') + '</ul>'
      : '';
    const gradeLine = lamp.grade_status
      ? `<p class="muted">色差判级态：<span class="${DF.statusTone(lamp.grade_status)}">${DF.esc(lamp.grade_status)}</span>` +
        (lamp.rank ? ` · 色差档：${DF.esc(lamp.rank)}` : '') + '</p>'
      : '';
    box.innerHTML = `<span class="lamp ${tone}">${DF.esc(text)}</span>${gradeLine}${reasons}`;
    const btn = document.getElementById('btn-seal');
    if (btn) btn.disabled = lamp.lamp !== 'green';
  }

  async function loadLamp() {
    const lot = document.getElementById('seal-lot')?.value?.trim();
    if (!lot) { DF.flash('请填写坯布批号', true); return; }
    try {
      const report = await DF.api('GET', `/api/dye/report/${encodeURIComponent(lot)}`);
      renderLamp(report.seal_lamp);
    } catch (ex) {
      DF.flash(String(ex.message || ex), true);
    }
  }

  document.getElementById('btn-seal-lamp')?.addEventListener('click', loadLamp);
  document.getElementById('seal-lot')?.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') { e.preventDefault(); loadLamp(); }
  });
  document.getElementById('seal-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const id = document.getElementById('seal-card-id')?.value?.trim();
    if (!id) { DF.flash('请填写色卡编号', true); return; }
    // 封样前再看一次灯，避免凭旧灯操作
    await loadLamp();
    if (document.getElementById('btn-seal')?.disabled) {
      DF.flash('齐套灯为红，封样已拦', true);
      return;
    }
    try {
      await DF.api('POST', `/api/cards/${encodeURIComponent(id)}/status`, { status: '已封样' });
      DF.flash('封样成功，已入封样账册', false);
      document.getElementById('btn-refresh')?.click();
      await loadLamp();
    } catch (ex) {
      DF.flash(String(ex.message || ex), true);
    }
  });
})();
