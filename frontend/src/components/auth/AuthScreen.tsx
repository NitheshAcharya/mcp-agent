import { useState, type FormEvent, type ReactElement } from 'react';
import { useAuth } from '../../hooks';
import { SparklesIcon } from '../ui';
import './auth.css';

export function AuthScreen(): ReactElement {
  const {
    isConfigured,
    authError,
    authNotice,
    clearAuthMessages,
    signInWithEmail,
    signUpWithEmail,
    signInWithGitHub,
  } = useAuth();

  const [mode, setMode] = useState<'signin' | 'signup'>('signin');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    if (!email.trim() || !password) return;
    setSubmitting(true);
    try {
      if (mode === 'signin') {
        await signInWithEmail(email.trim(), password);
      } else {
        await signUpWithEmail(email.trim(), password);
      }
    } catch {
      // Error message is handled by AuthContext
    } finally {
      setSubmitting(false);
    }
  }

  async function handleGitHub(): Promise<void> {
    setSubmitting(true);
    try {
      await signInWithGitHub();
    } catch {
      setSubmitting(false);
    }
  }

  function toggleMode(): void {
    clearAuthMessages();
    setMode((prev) => (prev === 'signin' ? 'signup' : 'signin'));
  }

  return (
    <div className="auth-page">
      <div className="auth-card">
        <div className="auth-brand">
          <span className="auth-brand-mark" aria-hidden="true">
            <SparklesIcon size={20} />
          </span>
          <div>
            <h1 className="auth-title">Universal MCP Agent</h1>
            <p className="auth-subtitle">
              {mode === 'signin'
                ? 'Sign in to access your private MCP workspaces'
                : 'Create your account to get started'}
            </p>
          </div>
        </div>

        {!isConfigured && (
          <div className="auth-banner-error" role="alert">
            Supabase Auth is not configured. Set <code>VITE_SUPABASE_URL</code> and{' '}
            <code>VITE_SUPABASE_ANON_KEY</code> in your frontend environment.
          </div>
        )}

        {authError && (
          <div className="auth-banner-error" role="alert">
            {authError}
          </div>
        )}

        {authNotice && (
          <div className="auth-banner-notice" role="status">
            {authNotice}
          </div>
        )}

        <button
          type="button"
          className="auth-oauth-btn"
          disabled={!isConfigured || submitting}
          onClick={() => void handleGitHub()}
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
            <path d="M12 0C5.37 0 0 5.37 0 12c0 5.3 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61-.546-1.387-1.333-1.757-1.333-1.757-1.09-.745.082-.73.082-.73 1.205.085 1.84 1.237 1.84 1.237 1.07 1.834 2.807 1.304 3.492.997.108-.775.418-1.305.762-1.605-2.665-.305-5.466-1.332-5.466-5.93 0-1.31.468-2.38 1.235-3.22-.124-.304-.535-1.524.117-3.176 0 0 1.008-.322 3.3 1.23a11.5 11.5 0 0 1 3.003-.404c1.02.005 2.047.138 3.006.404 2.29-1.552 3.297-1.23 3.297-1.23.654 1.652.243 2.872.12 3.176.77.84 1.233 1.91 1.233 3.22 0 4.61-2.807 5.624-5.48 5.92.43.372.824 1.102.824 2.222 0 1.606-.014 2.898-.014 3.293 0 .322.216.694.825.576C20.565 21.795 24 17.295 24 12 24 5.37 18.63 0 12 0z" />
          </svg>
          <span>Continue with GitHub</span>
        </button>

        <div className="auth-divider">or</div>

        <form className="auth-form" onSubmit={(e) => void handleSubmit(e)}>
          <div className="auth-field">
            <label htmlFor="auth-email">Email</label>
            <input
              id="auth-email"
              type="email"
              autoComplete="email"
              required
              disabled={!isConfigured || submitting}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
            />
          </div>

          <div className="auth-field">
            <label htmlFor="auth-password">Password</label>
            <input
              id="auth-password"
              type="password"
              autoComplete={mode === 'signin' ? 'current-password' : 'new-password'}
              required
              minLength={6}
              disabled={!isConfigured || submitting}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
            />
          </div>

          <button
            type="submit"
            className="auth-submit-btn"
            disabled={!isConfigured || submitting}
          >
            {submitting
              ? 'Please wait…'
              : mode === 'signin'
                ? 'Sign In'
                : 'Create Account'}
          </button>
        </form>

        <div className="auth-switch">
          {mode === 'signin' ? (
            <>
              Don&apos;t have an account?
              <button type="button" onClick={toggleMode}>
                Sign up
              </button>
            </>
          ) : (
            <>
              Already have an account?
              <button type="button" onClick={toggleMode}>
                Sign in
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
