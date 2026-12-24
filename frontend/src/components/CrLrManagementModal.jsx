import React, { useEffect, useState } from 'react';
import { X, ShieldCheck, UserPlus, Trash2, RefreshCw } from 'lucide-react';

const ROLE_LABELS = {
  main_lr: 'Main LR',
  batch_cr: 'Batch CR',
  batch_lr: 'Batch LR',
};

export default function CrLrManagementModal({ isOpen, onClose, token }) {
  const [students, setStudents] = useState([]);
  const [assignments, setAssignments] = useState([]);
  const [studentId, setStudentId] = useState('');
  const [role, setRole] = useState('batch_cr');
  const [batch, setBatch] = useState('');
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const headers = { Authorization: `Bearer ${token}` };
      const [sRes, aRes] = await Promise.all([
        fetch('/api/students', { headers }),
        fetch('/api/crlr/assignments', { headers }),
      ]);
      const sData = await sRes.json();
      const aData = await aRes.json();
      if (!sRes.ok) throw new Error(sData.detail || 'Could not load students');
      if (!aRes.ok) throw new Error(aData.detail || 'Could not load CR/LR assignments');
      setStudents(sData);
      setAssignments(aData);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { if (isOpen) load(); }, [isOpen]);


  const selected = students.find(s => String(s.id) === String(studentId));

  const assign = async () => {
    if (!studentId) return setError('Select a student first.');
    if (role !== 'main_lr' && !batch) return setError('Select the batch for a batch CR/LR.');
    setLoading(true); setError(''); setMessage('');
    try {
      const res = await fetch('/api/crlr/assignments', {
        method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify({ student_id: Number(studentId), role, batch: role === 'main_lr' ? null : batch }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Assignment failed');
      setMessage(`${selected?.name || 'Student'} is now ${ROLE_LABELS[role]}. They must complete first-login email verification.`);
      setStudentId(''); setBatch(''); setRole('batch_cr'); await load();
    } catch (e) { setError(e.message); } finally { setLoading(false); }
  };

  const remove = async (id) => {
    if (!window.confirm('Remove this CR/LR role? The student account remains intact.')) return;
    setLoading(true); setError('');
    try {
      const res = await fetch(`/api/crlr/assignments/${id}`, { method: 'DELETE', headers: { Authorization: `Bearer ${token}` } });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Could not remove assignment');
      await load();
    } catch (e) { setError(e.message); } finally { setLoading(false); }
  };

  if (!isOpen) return null;
  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-white w-full max-w-5xl max-h-[90vh] rounded-3xl shadow-2xl border border-slate-200 overflow-hidden flex flex-col">
        <div className="p-5 bg-slate-900 text-white flex items-center justify-between">
          <div><div className="flex items-center gap-2"><ShieldCheck className="w-5 h-5 text-amber-400" /><h3 className="text-lg font-black">CR / LR Management</h3></div><p className="text-xs text-slate-400 mt-1">Main CR assigns privileges from the existing student roster.</p></div>
          <button onClick={onClose} className="p-2 rounded-xl hover:bg-slate-800"><X className="w-5 h-5" /></button>
        </div>
        <div className="p-5 overflow-y-auto space-y-5">
          {error && <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs font-bold">{error}</div>}
          {message && <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs font-bold">{message}</div>}
          <div className="grid md:grid-cols-4 gap-3 p-4 bg-slate-50 rounded-2xl border border-slate-200">
            <div className="md:col-span-2">
              <label className="text-[11px] font-black uppercase text-slate-500">Student</label>
              <select
                value={studentId}
                onChange={e => {
                  setStudentId(e.target.value);
                  const s = students.find(x => String(x.id) === e.target.value);
                  setBatch(s?.batch || '');
                }}
                className="w-full mt-1 px-3 py-2.5 rounded-xl border border-slate-300 text-sm"
              >
                <option value="">Select student</option>
                {students.map(s => (
                  <option key={s.id} value={s.id}>{s.reg_no} · {s.name} · {s.batch}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-[11px] font-black uppercase text-slate-500">Role</label>
              <select
                value={role}
                onChange={e => {
                  const next = e.target.value;
                  setRole(next);
                  if (next === 'main_lr') setBatch('');
                }}
                className="w-full mt-1 px-3 py-2.5 rounded-xl border border-slate-300 text-sm"
              >
                <option value="main_lr">Main LR</option>
                <option value="batch_cr">Batch CR</option>
                <option value="batch_lr">Batch LR</option>
              </select>
            </div>
            <div className="flex flex-col justify-end">
              {role !== 'main_lr' ? (
                <>
                  <label className="text-[11px] font-black uppercase text-slate-500">Batch</label>
                  <select value={batch} onChange={e => setBatch(e.target.value)} className="w-full mt-1 px-3 py-2.5 rounded-xl border border-slate-300 text-sm">
                    <option value="">Select batch</option>
                    <option>Batch 1</option><option>Batch 2</option><option>Batch 3</option>
                  </select>
                </>
              ) : (
                <div className="h-[42px] flex items-center text-xs font-bold text-slate-400">Batch scope: All</div>
              )}
              <button onClick={assign} disabled={loading || !studentId} className="w-full mt-2 py-2.5 rounded-xl bg-amber-600 text-white font-black text-xs flex items-center justify-center gap-2 disabled:opacity-50">
                <UserPlus className="w-4 h-4" />Assign
              </button>
            </div>
          </div>
          <div className="flex items-center justify-between"><h4 className="font-black text-slate-900">Active assignments</h4><button onClick={load} className="p-2 rounded-xl border border-slate-200 hover:bg-slate-50"><RefreshCw className="w-4 h-4" /></button></div>
          <div className="overflow-auto border border-slate-200 rounded-2xl"><table className="w-full text-xs"><thead className="bg-slate-50 text-slate-500 uppercase"><tr><th className="p-3 text-left">Reg No</th><th className="p-3 text-left">Student</th><th className="p-3 text-left">Role</th><th className="p-3 text-left">Batch</th><th className="p-3 text-left">Activation</th><th /></tr></thead><tbody>{assignments.map(a => <tr key={a.id} className="border-t border-slate-100"><td className="p-3 font-mono font-bold">{a.reg_no}</td><td className="p-3 font-bold">{a.name}<div className="text-[10px] text-slate-400">{a.email}</div></td><td className="p-3 font-black">{ROLE_LABELS[a.role] || a.role}</td><td className="p-3">{a.assigned_batch || 'All'}</td><td className="p-3">{a.password_changed_at ? <span className="text-emerald-700 font-bold">Activated</span> : <span className="text-amber-700 font-bold">First login pending</span>}</td><td className="p-3 text-right"><button onClick={() => remove(a.id)} className="p-2 rounded-lg text-rose-600 hover:bg-rose-50" title="Remove role"><Trash2 className="w-4 h-4" /></button></td></tr>)}{!assignments.length && <tr><td colSpan="6" className="p-8 text-center text-slate-400">No Main LR / Batch CR / Batch LR assignments yet.</td></tr>}</tbody></table></div>
          <div className="text-[11px] text-slate-500 bg-blue-50 border border-blue-100 rounded-xl p-3">A CR/LR role never creates a second student identity. It is attached to the existing student. Removing the role does not delete the student's attendance or account.</div>
        </div>
      </div>
    </div>
  );
}
