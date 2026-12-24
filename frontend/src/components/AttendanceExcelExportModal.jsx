import React, { useEffect, useMemo, useState } from 'react';
import { FileSpreadsheet, Download, X, Loader2, CheckCircle2, AlertTriangle } from 'lucide-react';
import { monthLabel } from '../utils/attendance';

export default function AttendanceExcelExportModal({ isOpen, onClose, user, token }) {
  const [options, setOptions] = useState(null);
  const isBatchRole = user?.role === 'batch_cr' || user?.role === 'batch_lr';
  const [mode, setMode] = useState(isBatchRole ? 'subject' : 'overall');
  const [subjectId, setSubjectId] = useState('');
  const [batch, setBatch] = useState('');
  const [period, setPeriod] = useState('all');
  const [detail, setDetail] = useState('monthly_and_cumulative');
  const [loading, setLoading] = useState(false);
  const [loadingOptions, setLoadingOptions] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    if (!isOpen) return;
    setMessage('');
    setError('');
    if (isBatchRole) setMode('subject');
    setLoadingOptions(true);
    fetch('/api/attendance/export/options', { headers: { Authorization: `Bearer ${token}` } })
      .then(async res => {
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Could not load export options');
        return data;
      })
      .then(data => {
        setOptions(data);
        const subjectList = isBatchRole ? (data.subjects || []).filter(s => String(s.type || '').toLowerCase() === 'lab') : (data.subjects || []);
        const first = subjectList?.[0];
        setSubjectId(first ? String(first.id) : '');
        setBatch(isBatchRole ? (user?.assigned_batch || '') : (data.batches?.[0] || ''));
        data.subjects = subjectList;
      })
      .catch(err => setError(err.message))
      .finally(() => setLoadingOptions(false));
  }, [isOpen]);

  const selectedSubject = useMemo(
    () => options?.subjects?.find(s => String(s.id) === String(subjectId)),
    [options, subjectId]
  );

  const isLab = selectedSubject?.type?.toLowerCase() === 'lab';

  const handleExport = async () => {
    setLoading(true);
    setError('');
    setMessage('');
    try {
      const body = {
        mode,
        subject_id: mode === 'subject' ? Number(subjectId) : null,
        batch: mode === 'subject' && isLab ? batch : null,
        months: period === 'all' ? options?.months || [] : [period],
        detail,
      };
      const res = await fetch('/api/attendance/export/excel', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || 'Excel export failed');
      }
      const blob = await res.blob();
      const disposition = res.headers.get('Content-Disposition') || '';
      const match = disposition.match(/filename="?([^";]+)"?/i);
      const filename = match?.[1] || `attendance_${mode}.xlsx`;
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setMessage('Excel file created successfully.');
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
      <div className="bg-white w-full max-w-xl rounded-3xl shadow-2xl border border-slate-200 overflow-hidden">
        <div className="px-6 py-5 bg-slate-900 text-white flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-2xl bg-emerald-500/20 flex items-center justify-center">
              <FileSpreadsheet className="w-5 h-5 text-emerald-300" />
            </div>
            <div>
              <h3 className="text-base font-black">Create Attendance Excel</h3>
              <p className="text-[11px] text-slate-300">Exam-ready attendance export from the live records</p>
            </div>
          </div>
          <button onClick={onClose} className="p-2 rounded-xl hover:bg-white/10 cursor-pointer"><X className="w-5 h-5" /></button>
        </div>

        <div className="p-6 space-y-5">
          {loadingOptions ? (
            <div className="py-12 flex items-center justify-center gap-2 text-sm text-slate-500"><Loader2 className="w-5 h-5 animate-spin" /> Loading subjects and semester...</div>
          ) : (
            <>
              <div>
                <label className="block text-xs font-black text-slate-500 uppercase tracking-wider mb-2">Export scope</label>
                <div className="grid grid-cols-2 gap-3">
                  {(isBatchRole ? [['subject', 'One Lab Subject', 'Only your assigned batch']] : [
                    ['overall', 'All Subjects', 'Theory first, labs after'],
                    ['subject', 'One Subject', 'Detailed date-wise sheet'],
                  ]).map(([value, title, desc]) => (
                    <button key={value} type="button" onClick={() => setMode(value)} className={`p-4 rounded-2xl border text-left cursor-pointer transition ${mode === value ? 'border-amber-500 bg-amber-50 ring-2 ring-amber-100' : 'border-slate-200 hover:bg-slate-50'}`}>
                      <div className="text-sm font-black text-slate-900">{title}</div>
                      <div className="text-[11px] text-slate-500 mt-1">{desc}</div>
                    </button>
                  ))}
                </div>
              </div>

              {mode === 'subject' && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <label className="block">
                    <span className="block text-xs font-bold text-slate-500 mb-1.5">Subject</span>
                    <select value={subjectId} onChange={e => setSubjectId(e.target.value)} className="w-full p-3 border border-slate-200 rounded-xl text-sm font-bold bg-white">
                      {options?.subjects?.map(s => <option key={s.id} value={s.id}>{s.code} • {s.name} • {s.type}</option>)}
                    </select>
                  </label>
                  {isLab && (
                    <label className="block">
                      <span className="block text-xs font-bold text-slate-500 mb-1.5">Lab batch</span>
                      <select value={batch} onChange={e => setBatch(e.target.value)} className="w-full p-3 border border-slate-200 rounded-xl text-sm font-bold bg-white">
                        {options?.batches?.map(b => <option key={b} value={b}>{b}</option>)}
                      </select>
                    </label>
                  )}
                </div>
              )}

              <div>
                <label className="block text-xs font-black text-slate-500 uppercase tracking-wider mb-2">Period</label>
                <select value={period} onChange={e => setPeriod(e.target.value)} className="w-full p-3 border border-slate-200 rounded-xl text-sm font-bold bg-white">
                  <option value="all">Entire semester ({options?.months?.map(monthLabel).join(' • ')})</option>
                  {options?.months?.map(m => <option key={m} value={m}>{monthLabel(m)}</option>)}
                </select>
              </div>

              <div>
                <label className="block text-xs font-black text-slate-500 uppercase tracking-wider mb-2">Report detail</label>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  {[
                    ['monthly_and_cumulative', 'Monthly + Cumulative'],
                    ['monthly', 'Monthly only'],
                    ['cumulative', 'Cumulative only'],
                  ].map(([value, title]) => (
                    <button key={value} type="button" onClick={() => setDetail(value)} className={`p-3 rounded-xl border text-xs font-black cursor-pointer ${detail === value ? 'border-emerald-500 bg-emerald-50 text-emerald-800' : 'border-slate-200 text-slate-600 hover:bg-slate-50'}`}>{title}</button>
                  ))}
                </div>
              </div>

              <div className="rounded-2xl bg-slate-50 border border-slate-200 p-4 text-[11px] text-slate-600 leading-relaxed">
                <strong className="text-slate-900">Excel rules:</strong> percentages are separate columns, cumulative values use integer attended/conducted counts, actual conducted sessions only are included, holidays/cancelled sessions are excluded, and batch labs export only the relevant students.
              </div>

              {error && <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700 flex gap-2"><AlertTriangle className="w-4 h-4 shrink-0" />{error}</div>}
              {message && <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-700 flex gap-2"><CheckCircle2 className="w-4 h-4 shrink-0" />{message}</div>}

              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={onClose} className="px-4 py-2.5 rounded-xl border border-slate-200 text-xs font-bold text-slate-600 hover:bg-slate-50 cursor-pointer">Close</button>
                <button type="button" disabled={loading || (mode === 'subject' && !subjectId) || (mode === 'subject' && isLab && !batch)} onClick={handleExport} className="px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-black flex items-center gap-2 disabled:opacity-50 cursor-pointer">
                  {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Download className="w-4 h-4" />}
                  {loading ? 'Creating...' : 'Create Excel'}
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
