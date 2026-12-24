(function () {
  'use strict';

  const STYLE_ID = 'kua-excel-bridge-style';
  const MODAL_ID = 'kua-excel-bridge-modal';

  function addStyles() {
    if (document.getElementById(STYLE_ID)) return;
    const style = document.createElement('style');
    style.id = STYLE_ID;
    style.textContent = `
      #${MODAL_ID}{position:fixed;inset:0;z-index:99999;display:flex;align-items:center;justify-content:center;padding:16px;background:rgba(15,23,42,.62);backdrop-filter:blur(3px);font-family:ui-sans-serif,system-ui,sans-serif}
      #${MODAL_ID} .kua-excel-card{width:min(560px,100%);background:#fff;border-radius:24px;box-shadow:0 25px 70px rgba(15,23,42,.25);overflow:hidden;border:1px solid #e2e8f0}
      #${MODAL_ID} .kua-excel-head{padding:20px 24px;background:#0f172a;color:#fff;display:flex;justify-content:space-between;align-items:center}
      #${MODAL_ID} .kua-excel-title{font-weight:900;font-size:16px;margin:0}
      #${MODAL_ID} .kua-excel-sub{font-size:11px;color:#cbd5e1;margin-top:3px}
      #${MODAL_ID} .kua-excel-body{padding:24px;display:grid;gap:18px}
      #${MODAL_ID} label{font-size:12px;font-weight:800;color:#64748b;display:grid;gap:7px}
      #${MODAL_ID} select{width:100%;padding:11px 12px;border:1px solid #cbd5e1;border-radius:12px;background:#fff;font-weight:700;color:#0f172a}
      #${MODAL_ID} .kua-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
      #${MODAL_ID} .kua-option{padding:12px;border:1px solid #e2e8f0;border-radius:14px;text-align:left;background:#fff;cursor:pointer}
      #${MODAL_ID} .kua-option.active{border-color:#f59e0b;background:#fffbeb;box-shadow:0 0 0 3px rgba(245,158,11,.12)}
      #${MODAL_ID} .kua-option strong{display:block;font-size:13px;color:#0f172a}
      #${MODAL_ID} .kua-option span{display:block;font-size:10px;color:#64748b;margin-top:3px}
      #${MODAL_ID} .kua-note{font-size:11px;line-height:1.55;color:#475569;background:#f8fafc;border:1px solid #e2e8f0;border-radius:14px;padding:12px}
      #${MODAL_ID} .kua-actions{display:flex;justify-content:flex-end;gap:8px}
      #${MODAL_ID} button{font-family:inherit}
      #${MODAL_ID} .kua-close{border:0;background:transparent;color:#cbd5e1;font-size:22px;cursor:pointer}
      #${MODAL_ID} .kua-secondary{padding:10px 16px;border:1px solid #e2e8f0;background:#fff;color:#475569;border-radius:12px;font-weight:800;cursor:pointer}
      #${MODAL_ID} .kua-primary{padding:10px 18px;border:0;background:#059669;color:#fff;border-radius:12px;font-weight:900;cursor:pointer}
      #${MODAL_ID} .kua-primary:disabled{opacity:.5;cursor:not-allowed}
      #${MODAL_ID} .kua-error{padding:10px 12px;border-radius:12px;background:#fef2f2;border:1px solid #fecaca;color:#b91c1c;font-size:11px}
      @media(max-width:520px){#${MODAL_ID} .kua-grid{grid-template-columns:1fr}}
    `;
    document.head.appendChild(style);
  }

  function textButton(label) {
    const buttons = Array.from(document.querySelectorAll('button'));
    return buttons.find(b => (b.textContent || '').trim() === label);
  }

  function createBridgeButton() {
    if (textButton('Create Attendance Excel')) return;
    const backup = textButton('Backup & Restore Database');
    if (!backup || !backup.parentElement) return;
    const button = backup.cloneNode(true);
    button.querySelectorAll('svg').forEach(svg => svg.remove());
    const icon = document.createElement('span');
    icon.textContent = '▦';
    icon.style.cssText = 'font-size:16px;color:#059669;width:16px;display:inline-flex;align-items:center;justify-content:center';
    button.innerHTML = '';
    button.appendChild(icon);
    const label = document.createElement('span');
    label.textContent = 'Create Attendance Excel';
    button.appendChild(label);
    button.addEventListener('click', openModal);
    backup.parentElement.insertBefore(button, backup);
  }

  function closeModal() {
    document.getElementById(MODAL_ID)?.remove();
  }

  async function openModal() {
    if (document.getElementById(MODAL_ID)) return;
    addStyles();
    const root = document.createElement('div');
    root.id = MODAL_ID;
    root.innerHTML = `
      <div class="kua-excel-card" role="dialog" aria-modal="true">
        <div class="kua-excel-head">
          <div><div class="kua-excel-title">Create Attendance Excel</div><div class="kua-excel-sub">Exam-ready export from the live attendance records</div></div>
          <button class="kua-close" aria-label="Close">×</button>
        </div>
        <div class="kua-excel-body">
          <div class="kua-grid" data-scope>
            <button class="kua-option active" data-mode="overall"><strong>All Subjects</strong><span>Theory first, labs after</span></button>
            <button class="kua-option" data-mode="subject"><strong>One Subject</strong><span>Detailed date-wise sheet</span></button>
          </div>
          <label data-subject-wrap style="display:none">Subject<select data-subject></select></label>
          <label data-batch-wrap style="display:none">Lab batch<select data-batch></select></label>
          <label>Period<select data-period></select></label>
          <div><label>Report detail</label><div class="kua-grid" data-detail>
            <button class="kua-option active" data-detail-value="monthly_and_cumulative"><strong>Monthly + Cumulative</strong></button>
            <button class="kua-option" data-detail-value="monthly"><strong>Monthly only</strong></button>
            <button class="kua-option" data-detail-value="cumulative"><strong>Cumulative only</strong></button>
          </div></div>
          <div class="kua-note">Percentages are separate columns. Cumulative values are integer attended/conducted counts. Holidays and cancelled classes are excluded. Batch lab sheets contain only the relevant batch students.</div>
          <div data-error style="display:none" class="kua-error"></div>
          <div class="kua-actions"><button class="kua-secondary" data-close>Close</button><button class="kua-primary" data-export disabled>Loading...</button></div>
        </div>
      </div>`;
    document.body.appendChild(root);
    root.querySelector('.kua-close').onclick = closeModal;
    root.querySelector('[data-close]').onclick = closeModal;
    root.addEventListener('click', e => { if (e.target === root) closeModal(); });

    let options;
    try {
      const response = await fetch('/api/attendance/export/options');
      options = await response.json();
      if (!response.ok) throw new Error(options.detail || 'Could not load export options');
    } catch (err) {
      showError(root, err.message);
      root.querySelector('[data-export]').disabled = true;
      root.querySelector('[data-export]').textContent = 'Unavailable';
      return;
    }

    const modeButtons = Array.from(root.querySelectorAll('[data-mode]'));
    const detailButtons = Array.from(root.querySelectorAll('[data-detail-value]'));
    const subjectSelect = root.querySelector('[data-subject]');
    const batchSelect = root.querySelector('[data-batch]');
    const periodSelect = root.querySelector('[data-period]');
    const subjectWrap = root.querySelector('[data-subject-wrap]');
    const batchWrap = root.querySelector('[data-batch-wrap]');
    const exportButton = root.querySelector('[data-export]');
    let mode = 'overall';
    let detail = 'monthly_and_cumulative';

    (options.subjects || []).forEach(s => {
      const o = document.createElement('option'); o.value = s.id; o.textContent = `${s.code} • ${s.name} • ${s.type}`; subjectSelect.appendChild(o);
    });
    (options.batches || []).forEach(b => {
      const o = document.createElement('option'); o.value = b; o.textContent = b; batchSelect.appendChild(o);
    });
    const all = document.createElement('option'); all.value = 'all'; all.textContent = `Entire semester (${(options.months || []).join(' • ')})`; periodSelect.appendChild(all);
    (options.months || []).forEach(m => { const o = document.createElement('option'); o.value = m; o.textContent = m; periodSelect.appendChild(o); });

    function selectedSubject() { return (options.subjects || []).find(s => String(s.id) === String(subjectSelect.value)); }
    function sync() {
      subjectWrap.style.display = mode === 'subject' ? 'grid' : 'none';
      const lab = mode === 'subject' && selectedSubject()?.type?.toLowerCase() === 'lab';
      batchWrap.style.display = lab ? 'grid' : 'none';
      exportButton.disabled = mode === 'subject' && (!subjectSelect.value || (lab && !batchSelect.value));
    }
    modeButtons.forEach(btn => btn.onclick = () => { mode = btn.dataset.mode; modeButtons.forEach(x => x.classList.toggle('active', x === btn)); sync(); });
    detailButtons.forEach(btn => btn.onclick = () => { detail = btn.dataset.detailValue; detailButtons.forEach(x => x.classList.toggle('active', x === btn)); });
    subjectSelect.onchange = sync;
    sync();
    exportButton.disabled = false;
    exportButton.textContent = 'Create Excel';

    exportButton.onclick = async () => {
      exportButton.disabled = true; exportButton.textContent = 'Creating...';
      try {
        const selected = selectedSubject();
        const payload = {
          mode,
          subject_id: mode === 'subject' ? Number(subjectSelect.value) : null,
          batch: mode === 'subject' && selected?.type?.toLowerCase() === 'lab' ? batchSelect.value : null,
          months: periodSelect.value === 'all' ? (options.months || []) : [periodSelect.value],
          detail,
        };
        const response = await fetch('/api/attendance/export/excel', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
        if (!response.ok) {
          const data = await response.json().catch(() => ({}));
          throw new Error(data.detail || 'Excel export failed');
        }
        const blob = await response.blob();
        const disposition = response.headers.get('Content-Disposition') || '';
        const match = disposition.match(/filename="?([^";]+)"?/i);
        const filename = match?.[1] || `attendance_${mode}.xlsx`;
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a'); a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
        closeModal();
      } catch (err) {
        showError(root, err.message);
        exportButton.disabled = false; exportButton.textContent = 'Create Excel';
      }
    };
  }

  function showError(root, message) {
    const box = root.querySelector('[data-error]');
    box.textContent = message || 'Something went wrong';
    box.style.display = 'block';
  }

  function monthSelector() {
    return Array.from(document.querySelectorAll('select')).find(select =>
      Array.from(select.options || []).some(o => /^(all|\d{4}-\d{2})$/.test(o.value)) &&
      (select.parentElement?.textContent || '').includes('Active Month')
    );
  }

  function protectMonthSelection() {
    const select = monthSelector();
    if (!select) return;
    const stored = localStorage.getItem('knowurattendance_month');
    if (!stored) return;
    const optionExists = Array.from(select.options).some(o => o.value === stored);
    if (optionExists && select.value !== stored) {
      // React's semester polling may write the backend's active_month back into the
      // controlled <select>. Restore the user's explicit selection when that happens.
      select.value = stored;
    }
    if (!select.dataset.kuaMonthGuard) {
      select.dataset.kuaMonthGuard = '1';
      select.addEventListener('change', () => {
        if (select.value) localStorage.setItem('knowurattendance_month', select.value);
      });
    }
  }

  function observe() {
    createBridgeButton();
    protectMonthSelection();
    const observer = new MutationObserver(() => {
      createBridgeButton();
      protectMonthSelection();
    });
    observer.observe(document.body, { childList: true, subtree: true });
    const monthPoll = window.setInterval(protectMonthSelection, 500);
    setTimeout(() => { observer.disconnect(); clearInterval(monthPoll); }, 120000);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', observe);
  else observe();
})();
