import { FormEvent, useState } from 'react';
import { login, register } from '../api';

export function AuthScreen({ onSignedIn }: { onSignedIn: () => Promise<void> }) {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const validation = !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) ? 'Enter a valid email address.'
    : password.length < 12 ? 'Passwords must be at least 12 characters.' : '';

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (validation) return setError(validation);
    setBusy(true); setError('');
    try {
      if (mode === 'register') await register(email, password); else await login(email, password);
      await onSignedIn();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sign-in failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth">
      <form className="card auth-card" onSubmit={submit} noValidate>
        <h1>Practice Desk</h1>
        <p className="muted">Evidence-backed document intelligence for accounting practices.</p>
        <div className="tabs">
          <button type="button" className={mode === 'login' ? 'tab active' : 'tab'} onClick={() => setMode('login')}>Sign in</button>
          <button type="button" className={mode === 'register' ? 'tab active' : 'tab'} onClick={() => setMode('register')}>Create account</button>
        </div>
        <label>Email<input type="email" autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} /></label>
        <label>Password<input type="password" autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
          value={password} onChange={e => setPassword(e.target.value)} /></label>
        {mode === 'register' && <p className="muted small">At least 12 characters.</p>}
        {error && <p className="alert" role="alert">{error}</p>}
        <button className="primary" disabled={busy}>{busy ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'}</button>
      </form>
    </div>
  );
}
