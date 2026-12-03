/* 色牢度染厂台 · grades（色差判级：落锤口，已判拒回刷） */
(function () {
  DF.bindPage({
    active: 'grades',
    apiBase: '/api/grades',
    preferredKeys: ['id', 'grade_no', 'lot_no', 'de_cmc', 'rank', 'status', 'note'],
    formMap: {
      de_cmc: (v) => Number(v),
    },
  });

  document.getElementById('adjudge-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const id = document.getElementById('adjudge-id')?.value?.trim();
    const rank = document.getElementById('adjudge-rank')?.value;
    if (!id || !rank) { DF.flash('须择定判级编号与色差档', true); return; }
    try {
      await DF.api('POST', `/api/grades/${encodeURIComponent(id)}/adjudge`, { rank });
      DF.flash('判级落锤成功，凭证已入染程切流账册', false);
      document.getElementById('btn-refresh')?.click();
    } catch (ex) {
      DF.flash(String(ex.message || ex), true);
    }
  });
})();
