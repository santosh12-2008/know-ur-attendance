import React, { useState } from 'react';
import { Shield, User, ArrowRight, AlertCircle, Sparkles, Mail, KeyRound, CheckCircle2 } from 'lucide-react';
import ForgotPasswordModal from './ForgotPasswordModal';

const ROLES = {
  student: { label: 'Student' },
  crlr: { label: 'CR / LR' },
};

function roleLabel(role) {
  return ROLES[role]?.label || role.toUpperCase();
}

export default function LoginView({ onLoginSuccess }) {
  const [role, setRole] = useState('student');
  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const [setupOpen, setSetupOpen] = useState(false);
  const [setupStep, setSetupStep] = useState(1);
  const [setupIdentifier, setSetupIdentifier] = useState('');
  const [setupEmail, setSetupEmail] = useState('');
  const [verificationId, setVerificationId] = useState('');
  const [maskedEmail, setMaskedEmail] = useState('');
  const [code, setCode] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [setupError, setSetupError] = useState('');
  const [setupMessage, setSetupMessage] = useState('');
  const [setupLoading, setSetupLoading] = useState(false);
  const [forgotOpen, setForgotOpen] = useState(false);

  const handleRoleChange = (newRole) => {
    setRole(newRole);
    setError('');
    setIdentifier('');
    setPassword('');
  };

  const openSetup = () => {
    setSetupOpen(true);
    setSetupStep(1);
    setSetupIdentifier(identifier.trim());
    setSetupEmail('');
    setVerificationId('');
    setMaskedEmail('');
    setCode('');
    setNewPassword('');
    setConfirmPassword('');
    setSetupError('');
    setSetupMessage('');
  };

  const closeSetup = () => {
    if (!setupLoading) setSetupOpen(false);
  };

  const startFirstLogin = async (e) => {
    e.preventDefault();
    setSetupError('');
    setSetupMessage('');
    setSetupLoading(true);
    try {
      const res = await fetch('/api/auth/first-login/start', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          role,
          identifier: setupIdentifier.trim(),
          // Students never type an email: the code goes to the email stored for the reg. no.
          // CR/LR must type the assigned email; the server rejects anything that does not match.
          email: role === 'student' ? '' : (setupEmail.trim() || (setupIdentifier.includes('@') ? setupIdentifier.trim() : '')).toLowerCase(),
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Could not start first-time setup');
      setVerificationId(data.verification_id);
      setMaskedEmail(data.masked_email);
      setSetupMessage(data.message || 'Verification code sent.');
      setSetupStep(2);
    } catch (err) {
      setSetupError(err.message);
    } finally {
      setSetupLoading(false);
    }
  };

  const verifyFirstLogin = async (e) => {
    e.preventDefault();
    setSetupError('');
    setSetupMessage('');
    setSetupLoading(true);
    try {
      const res = await fetch('/api/auth/first-login/verify', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ verification_id: verificationId, code: code.trim() }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Invalid verification code');
      setSetupMessage('Email verified. Create your password.');
      setSetupStep(3);
    } catch (err) {
      setSetupError(err.message);
    } finally {
      setSetupLoading(false);
    }
  };

  const completeFirstLogin = async (e) => {
    e.preventDefault();
    setSetupError('');
    if (newPassword !== confirmPassword) {
      setSetupError('The two passwords do not match.');
      return;
    }
    setSetupLoading(true);
    try {
      const res = await fetch('/api/auth/first-login/complete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ verification_id: verificationId, new_password: newPassword }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Could not create password');
      setSetupMessage('Account setup complete. Signing you in…');
      setTimeout(() => onLoginSuccess(data), 250);
    } catch (err) {
      setSetupError(err.message);
    } finally {
      setSetupLoading(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const res = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ reg_no: identifier.trim(), password: password.trim(), role }),
      });
      const data = await res.json();
      if (res.status === 428 || data?.detail?.toLowerCase?.().includes('first-time account setup')) {
        setSetupIdentifier(identifier.trim());
        setSetupOpen(true);
        setSetupStep(1);
        setSetupError(role === 'student' ? 'First-time setup is required. Click Send verification code to receive a code on your registered email.' : 'First-time setup is required. Enter the email assigned to this account to receive a code.');
        return;
      }
      if (!res.ok) throw new Error(data.detail || 'Authentication failed. Please check your credentials.');
      onLoginSuccess(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const setupIdentityHint = role === 'student'
    ? 'Enter your registration number. A 6-digit code is sent to the email already stored for you.'
    : 'Main CR: enter your username and the Main CR email configured for this portal. Main LR / Batch CR / Batch LR: enter the registration number the Main CR assigned to you and the email stored on that student record. Only CR-authorised people can continue.';

  return (
    <div className="min-h-[85vh] flex flex-col justify-center items-center px-4 sm:px-6 lg:px-8 py-8">
      <div className="text-center mb-8 max-w-xl">
        <div className="inline-flex items-center space-x-2 bg-blue-50 border border-blue-200 text-blue-800 text-xs font-semibold px-3 py-1 rounded-full mb-3 shadow-2xs">
          <Sparkles className="w-3.5 h-3.5 text-blue-600" />
          <span>Andhra University College of Engineering (Autonomous)</span>
        </div>
        <h2 className="text-3xl font-extrabold text-slate-900 tracking-tight sm:text-4xl">KnowUrAttendance</h2>
        <p className="mt-2 text-sm text-slate-600">Department of Computer Science & Systems Engineering</p>
      </div>

      <div className="w-full max-w-md bg-white rounded-2xl border border-slate-200 shadow-xl overflow-hidden">
        <div className="grid grid-cols-2 p-1.5 bg-slate-100 border-b border-slate-200 text-xs font-semibold">
          <button type="button" onClick={() => handleRoleChange('student')} className={`flex items-center justify-center gap-1.5 py-2.5 rounded-xl transition ${role === 'student' ? 'bg-white text-slate-900 shadow-xs font-bold' : 'text-slate-600 hover:text-slate-900'}`}>
            <User className="w-4 h-4" /><span>Student</span>
          </button>
          <button type="button" onClick={() => handleRoleChange('crlr')} className={`flex items-center justify-center gap-1.5 py-2.5 rounded-xl transition ${role === 'crlr' ? 'bg-white text-slate-900 shadow-xs font-bold' : 'text-slate-600 hover:text-slate-900'}`}>
            <Shield className="w-4 h-4" /><span>CR / LR</span>
          </button>
        </div>

        <div className="p-6 sm:p-8">
          {error && <div className="mb-4 flex items-start gap-2.5 bg-red-50 border border-red-200 text-red-700 p-3 rounded-xl text-xs"><AlertCircle className="w-4 h-4 shrink-0 mt-0.5" /><span>{error}</span></div>}
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1.5">
                {role === 'student' ? 'Registration Number or Assigned Email' : 'Main CR Username or Email / CR-LR Registration Number'}
              </label>
              <input type="text" required autoComplete="username" value={identifier} onChange={(e) => setIdentifier(e.target.value)} placeholder={role === 'student' ? 'Registration number or email' : 'Main CR username or assigned registration number'} className="w-full px-3.5 py-2.5 bg-slate-50 border border-slate-300 rounded-xl text-sm font-medium text-slate-900 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-500 transition" />
            </div>
            <div>
              <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1.5">Password</label>
              <input type="password" required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Your created password" className="w-full px-3.5 py-2.5 bg-slate-50 border border-slate-300 rounded-xl text-sm font-medium text-slate-900 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-500 transition" />
            </div>
            <button type="submit" disabled={loading} className="w-full flex items-center justify-center gap-2 py-3 px-4 rounded-xl text-sm font-bold text-white bg-slate-900 hover:bg-slate-800 transition shadow-md disabled:opacity-50">
              {loading ? <div className="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin" /> : <><span>Sign In as {roleLabel(role)}</span><ArrowRight className="w-4 h-4" /></>}
            </button>
          </form>
          <button type="button" onClick={() => setForgotOpen(true)} className="mt-4 w-full text-sm font-bold text-amber-700 hover:text-amber-800">Forgot password? Verify your email</button>
          <div className="mt-5 pt-5 border-t border-slate-100">
            <button type="button" onClick={openSetup} className="w-full text-sm font-bold text-blue-700 hover:text-blue-800">First time here? Set up your account</button>
            <p className="mt-1 text-center text-[11px] text-slate-400">Verification is sent only to the email already stored for this account.</p>
          </div>
        </div>
      </div>

      {setupOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm">
          <div className="bg-white w-full max-w-md rounded-3xl p-6 shadow-2xl border border-slate-200">
            <div className="flex items-start justify-between mb-5">
              <div>
                <div className="text-xs font-bold uppercase tracking-wider text-blue-600">First-time setup · {roleLabel(role)}</div>
                <h3 className="text-xl font-black text-slate-900 mt-1">Verify your assigned email</h3>
              </div>
              <button type="button" onClick={closeSetup} className="text-slate-400 hover:text-slate-700 text-xl">×</button>
            </div>
            <div className="flex items-center gap-2 mb-5 text-[11px] font-bold">
              {[['1','Identity'],['2','Code'],['3','Password']].map(([n,label]) => <div key={n} className={`flex-1 text-center py-2 rounded-lg ${Number(n) === setupStep ? 'bg-blue-50 text-blue-700' : Number(n) < setupStep ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-400'}`}>{n}. {label}</div>)}
            </div>
            {setupError && <div className="mb-4 flex items-start gap-2 bg-rose-50 border border-rose-200 text-rose-700 p-3 rounded-xl text-xs"><AlertCircle className="w-4 h-4 shrink-0" />{setupError}</div>}
            {setupMessage && <div className="mb-4 flex items-start gap-2 bg-emerald-50 border border-emerald-200 text-emerald-700 p-3 rounded-xl text-xs"><CheckCircle2 className="w-4 h-4 shrink-0" />{setupMessage}</div>}

            {setupStep === 1 && (
              <form onSubmit={startFirstLogin} className="space-y-4">
                <div className="p-3 bg-slate-50 rounded-xl text-xs text-slate-600">{setupIdentityHint}</div>
                <div>
                  <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1.5">{role === 'student' ? 'Registration Number' : 'Main CR username / assigned registration number'}</label>
                  <input required value={setupIdentifier} onChange={(e) => setSetupIdentifier(e.target.value)} className="w-full px-3.5 py-2.5 bg-slate-50 border border-slate-300 rounded-xl text-sm" placeholder={role === 'student' ? 'Enter your registration number' : 'Main CR username or your assigned registration number'} />
                </div>
                {role === 'crlr' && (
                  <div>
                    <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1.5"><Mail className="inline w-3.5 h-3.5 mr-1" />Assigned email</label>
                    <input required type="email" value={setupEmail} onChange={(e) => setSetupEmail(e.target.value)} className="w-full px-3.5 py-2.5 bg-slate-50 border border-slate-300 rounded-xl text-sm" placeholder="Must match the email on record for this account" />
                  </div>
                )}
                <button disabled={setupLoading} className="w-full py-3 rounded-xl bg-blue-600 text-white font-bold disabled:opacity-50">{setupLoading ? 'Sending code…' : 'Send verification code'}</button>
              </form>
            )}
            {setupStep === 2 && (
              <form onSubmit={verifyFirstLogin} className="space-y-4">
                <p className="text-sm text-slate-600">We sent a 6-digit code to <strong>{maskedEmail}</strong>.</p>
                <input required inputMode="numeric" pattern="[0-9]{6}" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))} className="w-full px-3.5 py-3 bg-slate-50 border border-slate-300 rounded-xl text-center text-2xl tracking-[0.5em] font-black" placeholder="000000" />
                <button disabled={setupLoading || code.length !== 6} className="w-full py-3 rounded-xl bg-blue-600 text-white font-bold disabled:opacity-50">{setupLoading ? 'Verifying…' : 'Verify email'}</button>
              </form>
            )}
            {setupStep === 3 && (
              <form onSubmit={completeFirstLogin} className="space-y-4">
                <div className="p-3 bg-emerald-50 rounded-xl text-xs text-emerald-800 font-semibold">Email verified. This password is only for this portal account. Your normal login will use your assigned identifier and this password.</div>
                <div><label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1.5"><KeyRound className="inline w-3.5 h-3.5 mr-1" />New password</label><input required type="password" minLength={6} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} className="w-full px-3.5 py-2.5 bg-slate-50 border border-slate-300 rounded-xl text-sm" placeholder="Create your password" /></div>
                <div><label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1.5">Confirm password</label><input required type="password" minLength={6} value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} className="w-full px-3.5 py-2.5 bg-slate-50 border border-slate-300 rounded-xl text-sm" placeholder="Repeat your password" /></div>
                <button disabled={setupLoading} className="w-full py-3 rounded-xl bg-emerald-600 text-white font-bold disabled:opacity-50">{setupLoading ? 'Creating password…' : 'Create password & continue'}</button>
              </form>
            )}
          </div>
        </div>
      )}
      <ForgotPasswordModal
        isOpen={forgotOpen}
        onClose={() => setForgotOpen(false)}
        role={role}
        initialIdentifier={identifier}
      />
      <div className="mt-6 text-center text-xs text-slate-400">© AUCE(A) Department of Computer Science & Systems Engineering</div>
    </div>
  );
}
