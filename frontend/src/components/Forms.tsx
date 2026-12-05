import { useState, type FormEvent } from 'react';
import { Eye, EyeOff } from 'lucide-react';
import { api } from '../lib/api';
import type { User } from '../types';
import { Notice } from './UI';

type Mode = 'login' | 'register' | 'reset';

export function AuthForm({ onSuccess }: { onSuccess: (user: User) => void }) {
  const [mode, setMode] = useState<Mode>('login');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const isRegister = mode === 'register';
  const isReset = mode === 'reset';
  const createsPassword = isRegister || isReset;

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    setBusy(true); setError(''); setMessage('');
    const form = e.currentTarget;
    const fields = new FormData(form);
    const email = String(fields.get('email') || '').trim();
    const password = String(fields.get('password') || '');
    try {
      if (isRegister) {
        if (password !== fields.get('confirm_password')) throw new Error('Las contraseñas no coinciden.');
        await api.register({ email, password, first_name: String(fields.get('first_name') || '').trim(), last_name: String(fields.get('last_name') || '').trim() });
        form.reset(); setShowPassword(false);
        setMessage('Cuenta creada como visitante. Inicia sesión con tu correo y contraseña. Los permisos de investigador, curador o administrador los asigna la administración.');
        setMode('login');
      } else if (isReset) {
        if (password !== fields.get('confirm_password')) throw new Error('Las contraseñas no coinciden.');
        await api.resetPassword({ email, code: String(fields.get('code') || '').trim(), new_password: password });
        form.reset(); setShowPassword(false);
        setMessage('Contraseña actualizada. Inicia sesión con tu nueva contraseña.');
        setMode('login');
      } else {
        const user = await api.login(email, password);
        form.reset(); onSuccess(user);
      }
    } catch (e) {
      setError((e as Error).message);
    } finally { setBusy(false); }
  }

  function switchTo(next: Mode) {
    setMode(next); setError(''); setMessage(''); setShowPassword(false);
  }

  return <form onSubmit={submit} aria-busy={busy}>
    <p className="form-intro">{isReset
      ? 'Pide a la administración un código de recuperación. Es de un solo uso y vence en 30 minutos.'
      : isRegister
        ? 'Crea una cuenta de visitante para consultar la plataforma.'
        : 'Ingresa con tu cuenta. Tus permisos se asignan según el perfil registrado en el servidor.'}</p>
    <fieldset disabled={busy} className="auth-fields">
      {isRegister && <div className="form-grid">
        <label className="field">Nombre<input name="first_name" required autoComplete="given-name" maxLength={80} /></label>
        <label className="field">Apellido<input name="last_name" required autoComplete="family-name" maxLength={80} /></label>
      </div>}
      <label className="field">Correo electrónico<input type="email" name="email" required autoComplete="username" placeholder="tu.correo@institucion.edu.co" maxLength={254} /></label>
      {isReset && <label className="field">Código de recuperación<input name="code" required autoComplete="one-time-code" placeholder="ABCDE-23456" maxLength={32} spellCheck={false} /></label>}
      <label className="field">{isReset ? 'Nueva contraseña' : 'Contraseña'}<div className="password-field">
        <input key={mode} name="password" type={showPassword ? 'text' : 'password'} required minLength={createsPassword ? 8 : 1} autoComplete={createsPassword ? 'new-password' : 'current-password'} />
        <button type="button" className="icon-btn" aria-label={showPassword ? 'Ocultar contraseña' : 'Mostrar contraseña'} aria-pressed={showPassword} onClick={() => setShowPassword(!showPassword)}>{showPassword ? <EyeOff size={18} /> : <Eye size={18} />}</button>
      </div></label>
      {createsPassword && <label className="field">Confirmar contraseña<input key={`confirm-${mode}`} type="password" name="confirm_password" required minLength={8} autoComplete="new-password" /></label>}
    </fieldset>
    {error && <Notice error>{error}</Notice>}
    {message && <Notice>{message}</Notice>}
    <button className="btn primary full-width" disabled={busy}>{busy ? 'Validando…' : isReset ? 'Cambiar contraseña' : isRegister ? 'Crear cuenta' : 'Iniciar sesión'}</button>
    {mode === 'login' && <>
      <button type="button" className="text-button auth-switch" disabled={busy} onClick={() => switchTo('register')}>Crear una cuenta de visitante</button>
      <button type="button" className="text-button auth-switch" disabled={busy} onClick={() => switchTo('reset')}>¿Olvidaste tu contraseña?</button>
    </>}
    {mode === 'register' && <button type="button" className="text-button auth-switch" disabled={busy} onClick={() => switchTo('login')}>Ya tengo una cuenta</button>}
    {mode === 'reset' && <button type="button" className="text-button auth-switch" disabled={busy} onClick={() => switchTo('login')}>Volver al inicio de sesión</button>}
  </form>;
}
