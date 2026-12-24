import React, { useState } from 'react';
import { KeyRound, Mail, ShieldCheck, AlertTriangle, X, CheckCircle2 } from 'lucide-react';

export default function PasswordResetModal({ isOpen, onClose, currentUser }) {
  const [step, setStep] = useState(1);
  const [verificationId, setVerificationId] = useState('');
  const [maskedEmail, setMaskedEmail] = useState('');
  const [code, setCode] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');

  if (!isOpen) return null;

  const identity = currentUser?.role === 'cr'
    ? currentUser?.username
    : currentUser?.reg_no;
  const role = currentUser?.role === 'student' ? 'student' : 'crlr';

  const reset = () => {
    setStep(1); setVerificationId(''); setMaskedEmail(''); setCode('');
    setNewPassword(''); setConfirmPassword(''); setLoading(false); setError(''); setMessage('');
  };

  const close = () => { if (!loading) { reset(); onClose(); } };

  const sendCode = async () => {
    setError(''); setMessage(''); setLoading(true);
    try {
      const res = await fetch('/api/auth/password-reset/start', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ role, identifier: identity }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Could not send verification code');
      setVerificationId(data.verification_id); setMaskedEmail(data.masked_email);
      setMessage(data.message || 'Verification code sent.'); setStep(2);
    } catch (e) { setError(e.message); } finally { setLoading(false); }
  };

  const verify = async (e) => {
    e.preventDefault(); setError(''); setMessage(''); setLoading(true);
    try {
      const res = await fetch('/api/auth/password-reset/verify', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ verification_id: verificationId, code: code.trim() }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Invalid verification code');
      setMessage(data.message); setStep(3);
    } catch (e) { setError(e.message); } finally { setLoading(false); }
  };

  const complete = async (e) => {
    e.preventDefault(); setError(''); setMessage('');
    if (newPassword !== confirmPassword) { setError('The two passwords do not match.'); return; }
    setLoading(true);
    try {
      const res = await fetch('/api/auth/password-reset/complete', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ verification_id: verificationId, new_password: newPassword }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Could not change password');
      setMessage(data.message || 'Password changed successfully.');
      setNewPassword(''); setConfirmPassword(''); setStep(4);
    } catch (e) { setError(e.message); } finally { setLoading(false); }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm">
      <div className="bg-white w-full max-w-md rounded-3xl p-6 shadow-2xl border border-slate-200">
        <div className="flex items-start justify-between mb-5">
          <div>
            <div className="text-xs font-bold uppercase tracking-wider text-blue-600">Secure password change</div>
            <h3 className="text-xl font-black text-slate-900 mt-1">Change password by email code</h3>
          </div>
          <button type="button" onClick={close} className="text-slate-400 hover:text-slate-700"><X className="w-5 h-5" /></button>
        </div>

        {error && <div className="mb-4 flex gap-2 bg-rose-50 border border-rose-200 text-rose-700 p-3 rounded-xl text-xs"><AlertTriangle className="w-4 h-4 shrink-0" />{error}</div>}
        {message && <div className="mb-4 flex gap-2 bg-emerald-50 border border-emerald-200 text-emerald-700 p-3 rounded-xl text-xs"><CheckCircle2 className="w-4 h-4 shrink-0" />{message}</div>}

        {step === 1 && <div className="space-y-4">
          <div className="p-3 bg-blue-50 border border-blue-200 rounded-xl text-xs text-blue-800">
            <Mail className="inline w-4 h-4 mr-1" /> A verification code will be sent only to the email already stored for this account. You cannot choose another email here.
          </div>
          <button type="button" onClick={sendCode} disabled={loading} className="w-full py-3 rounded-xl bg-blue-600 text-white font-bold disabled:opacity-50">
            {loading ? 'Sending code…' : 'Send verification code'}
          </button>
        </div>}

        {step === 2 && <form onSubmit={verify} className="space-y-4">
          <p className="text-sm text-slate-600">Code sent to <strong>{maskedEmail}</strong>.</p>
          <input required inputMode="numeric" pattern="[0-9]{6}" maxLength={6} value={code} onChange={e => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))} className="w-full px-3.5 py-3 bg-slate-50 border border-slate-300 rounded-xl text-center text-2xl tracking-[0.5em] font-black" placeholder="000000" />
          <button disabled={loading || code.length !== 6} className="w-full py-3 rounded-xl bg-blue-600 text-white font-bold disabled:opacity-50">{loading ? 'Verifying…' : 'Verify code'}</button>
        </form>}

        {step === 3 && <form onSubmit={complete} className="space-y-4">
          <div className="p-3 bg-emerald-50 rounded-xl text-xs text-emerald-800"><ShieldCheck className="inline w-4 h-4 mr-1" /> Email verified. Create your new portal password.</div>
          <input required type="password" minLength={6} value={newPassword} onChange={e => setNewPassword(e.target.value)} className="w-full px-3.5 py-2.5 bg-slate-50 border border-slate-300 rounded-xl text-sm" placeholder="New password" />
          <input required type="password" minLength={6} value={confirmPassword} onChange={e => setConfirmPassword(e.target.value)} className="w-full px-3.5 py-2.5 bg-slate-50 border border-slate-300 rounded-xl text-sm" placeholder="Confirm new password" />
          <button disabled={loading} className="w-full py-3 rounded-xl bg-emerald-600 text-white font-bold disabled:opacity-50">{loading ? 'Changing password…' : 'Change password'}</button>
        </form>}

        {step === 4 && <div className="space-y-4">
          <div className="p-4 bg-emerald-50 border border-emerald-200 rounded-xl text-sm text-emerald-800 font-semibold">Password changed. For security, sign out and sign in again using the new password.</div>
          <button type="button" onClick={close} className="w-full py-3 rounded-xl bg-slate-900 text-white font-bold">Close</button>
        </div>}
      </div>
    </div>
  );
}
