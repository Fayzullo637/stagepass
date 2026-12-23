import React, { useEffect, useState } from 'react';
import { X, Ticket, Lock, Mail, User as UserIcon, Phone, AlertTriangle, CreditCard, CheckCircle2, Settings } from 'lucide-react';
import { apiFetch, formatUZS, setStoredToken } from '../api';
import type { User } from '../types';
import { useI18n } from '../i18n';

function useEscapeClose(onClose: () => void) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);
}

interface AuthModalProps {
  mode: 'login' | 'register';
  onClose: () => void;
  onAuthSuccess: () => Promise<void>;
}

export const AuthModal: React.FC<AuthModalProps> = ({ mode: initialMode, onClose, onAuthSuccess }) => {
  useEscapeClose(onClose);
  const [mode, setMode] = useState<'login' | 'register'>(initialMode);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('+998 90 ');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const endpoint = mode === 'login' ? '/api/auth/login' : '/api/auth/register';
      const payload =
        mode === 'login'
          ? { username, password }
          : { username, full_name: fullName, email, phone, password };
      const res = await apiFetch<{ token: string; user: User }>(endpoint, {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      setStoredToken(res.token);
      await onAuthSuccess();
      onClose();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      onClick={onClose}
      className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="bg-[#121216] rounded-xl border border-zinc-800 max-w-md w-full p-6 shadow-2xl"
      >
        <div className="flex items-center justify-between mb-5">
          <div className="flex items-center gap-2.5">
            <span className="w-7 h-7 rounded bg-[#FF2E54] text-white flex items-center justify-center">
              <Ticket className="w-4 h-4 -rotate-12" />
            </span>
            <span className="font-display font-bold text-base text-white">STAGEPASS Account</span>
          </div>
          <button onClick={onClose} className="text-zinc-500 hover:text-white p-1" aria-label="Close">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="grid grid-cols-2 p-1 rounded-md bg-zinc-900 border border-zinc-800 mb-5 text-xs font-semibold">
          <button
            type="button"
            onClick={() => {
              setMode('login');
              setError(null);
            }}
            className={`py-2 rounded transition-colors ${
              mode === 'login' ? 'bg-zinc-100 text-zinc-950' : 'text-zinc-400 hover:text-white'
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => {
              setMode('register');
              setError(null);
            }}
            className={`py-2 rounded transition-colors ${
              mode === 'register' ? 'bg-zinc-100 text-zinc-950' : 'text-zinc-400 hover:text-white'
            }`}
          >
            Create Account
          </button>
        </div>

        {error && (
          <div className="mb-4 p-3 rounded-md bg-rose-950/60 border border-rose-800 text-xs text-rose-200 flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0 text-[#FF2E54]" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-3 text-sm">
          <div>
            <label className="block text-xs font-medium text-zinc-400 mb-1">
              {mode === 'login' ? 'Username or Email' : 'Username'}
            </label>
            <div className="relative">
              <UserIcon className="w-4 h-4 text-zinc-500 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder={mode === 'login' ? 'azizbek or you@mail.uz' : 'azizbek_uz'}
                className="w-full h-10 pl-9 pr-3 rounded-md bg-zinc-900 border border-zinc-800 text-white placeholder:text-zinc-600 focus:border-zinc-500 focus:outline-none"
              />
            </div>
          </div>

          {mode === 'register' && (
            <>
              <div>
                <label className="block text-xs font-medium text-zinc-400 mb-1">Full Name</label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Sardorbek Alimov"
                  className="w-full h-10 px-3 rounded-md bg-zinc-900 border border-zinc-800 text-white placeholder:text-zinc-600 focus:border-zinc-500 focus:outline-none"
                />
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-zinc-400 mb-1">Email</label>
                  <div className="relative">
                    <Mail className="w-3.5 h-3.5 text-zinc-500 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      type="email"
                      required
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="you@mail.uz"
                      className="w-full h-10 pl-8 pr-3 rounded-md bg-zinc-900 border border-zinc-800 text-white placeholder:text-zinc-600 focus:border-zinc-500 focus:outline-none text-xs"
                    />
                  </div>
                </div>
                <div>
                  <label className="block text-xs font-medium text-zinc-400 mb-1">Phone</label>
                  <div className="relative">
                    <Phone className="w-3.5 h-3.5 text-zinc-500 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      type="text"
                      required
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      className="w-full h-10 pl-8 pr-3 rounded-md bg-zinc-900 border border-zinc-800 text-white focus:border-zinc-500 focus:outline-none text-xs"
                    />
                  </div>
                </div>
              </div>
            </>
          )}

          <div>
            <label className="block text-xs font-medium text-zinc-400 mb-1">Password</label>
            <div className="relative">
              <Lock className="w-4 h-4 text-zinc-500 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full h-10 pl-9 pr-3 rounded-md bg-zinc-900 border border-zinc-800 text-white placeholder:text-zinc-600 focus:border-zinc-500 focus:outline-none"
              />
            </div>
          </div>

          {mode === 'register' && (
            <p className="text-[11px] text-emerald-300 bg-emerald-950/40 border border-emerald-900/70 rounded-md px-3 py-2">
              Includes <strong>100 welcome Loyalty Points</strong>. Top up via HUMO / UZCARD / CLICK anytime and use promo{' '}
              <strong className="font-mono">WELCOME10</strong> for 10% off.
            </p>
          )}

          <button
            type="submit"
            disabled={busy}
            className="w-full py-2.5 rounded-md bg-[#FF2E54] hover:bg-[#E11D48] text-white font-semibold text-sm transition-colors disabled:opacity-50"
          >
            {busy ? 'Please wait...' : mode === 'login' ? 'Sign In' : 'Create Account'}
          </button>
        </form>
      </div>
    </div>
  );
};

interface WalletTopUpModalProps {
  currentBalance: number;
  onClose: () => void;
  onTopUp: (amount: number) => Promise<void>;
}

export const WalletTopUpModal: React.FC<WalletTopUpModalProps> = ({ currentBalance, onClose, onTopUp }) => {
  const { t } = useI18n();
  useEscapeClose(onClose);
  const [amount, setAmount] = useState(500000);
  const [customInput, setCustomInput] = useState('');
  const [method, setMethod] = useState<'UZCARD' | 'HUMO' | 'CLICK' | 'VISA'>('HUMO');
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const effectiveAmount = customInput.trim() ? Number(customInput) : amount;

  const handleConfirm = async () => {
    if (!Number.isFinite(effectiveAmount) || effectiveAmount < 10000 || effectiveAmount > 50000000) {
      setError('Enter an amount between 10,000 UZS and 50,000,000 UZS.');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await onTopUp(Math.round(effectiveAmount));
      setDone(true);
      setTimeout(() => onClose(), 850);
    } catch (err: any) {
      setError(err.message || 'Top-up failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      onClick={onClose}
      className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="bg-[#121216] rounded-xl border border-zinc-800 max-w-md w-full p-6 shadow-2xl"
      >
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <CreditCard className="w-5 h-5 text-[#FF2E54]" />
            <h3 className="font-display font-bold text-lg text-white">{t('topUpWallet')}</h3>
          </div>
          <button onClick={onClose} className="text-zinc-500 hover:text-white" aria-label="Close">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-3.5 rounded-md bg-zinc-900 border border-zinc-800 mb-4 flex items-center justify-between">
          <span className="text-xs text-zinc-400">{t('currentBalance')}</span>
          <span className="font-display font-bold text-base text-white tabular-nums">
            {formatUZS(currentBalance)}
          </span>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleConfirm();
          }}
        >
        <div className="mb-4">
          <label className="block text-xs font-medium text-zinc-400 mb-2">Payment Method</label>
          <div className="grid grid-cols-4 gap-2">
            {(['HUMO', 'UZCARD', 'CLICK', 'VISA'] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setMethod(m)}
                className={`py-2 rounded-md border text-xs font-semibold transition-colors ${
                  method === m
                    ? 'bg-white text-zinc-950 border-white'
                    : 'bg-zinc-900 text-zinc-300 border-zinc-800 hover:border-zinc-600'
                }`}
              >
                {m}
              </button>
            ))}
          </div>
        </div>

        <div className="mb-4">
          <label className="block text-xs font-medium text-zinc-400 mb-2">Amount (UZS)</label>
          <div className="grid grid-cols-2 gap-2 mb-2.5">
            {[250000, 500000, 1000000, 2000000].map((val) => (
              <button
                key={val}
                type="button"
                onClick={() => {
                  setAmount(val);
                  setCustomInput('');
                  setError(null);
                }}
                className={`py-2 rounded-md border text-xs font-semibold tabular-nums transition-colors ${
                  !customInput.trim() && amount === val
                    ? 'bg-[#FF2E54]/15 text-white border-[#FF2E54]'
                    : 'bg-zinc-900 text-zinc-300 border-zinc-800 hover:border-zinc-600'
                }`}
              >
                +{formatUZS(val)}
              </button>
            ))}
          </div>
          <input
            type="number"
            min={10000}
            max={50000000}
            step={1000}
            value={customInput}
            onChange={(e) => {
              setCustomInput(e.target.value);
              setError(null);
            }}
            placeholder="Custom amount (e.g. 350000)"
            className="w-full h-10 px-3 rounded-md bg-zinc-900 border border-zinc-800 text-xs text-white placeholder:text-zinc-600 tabular-nums focus:border-zinc-500 focus:outline-none"
          />
        </div>

        {error && (
          <div className="mb-4 p-3 rounded-md bg-rose-950/60 border border-rose-800 text-xs text-rose-200 flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0 text-[#FF2E54]" />
            <span>{error}</span>
          </div>
        )}

        {done ? (
          <div className="py-2.5 rounded-md bg-emerald-950/60 border border-emerald-800 text-emerald-300 text-sm font-semibold flex items-center justify-center gap-2">
            <CheckCircle2 className="w-4 h-4" />
            <span>Added {formatUZS(Math.round(effectiveAmount))} via {method}</span>
          </div>
        ) : (
          <button
            type="submit"
            disabled={busy || !Number.isFinite(effectiveAmount) || effectiveAmount <= 0}
            className="w-full py-2.5 rounded-md bg-[#FF2E54] hover:bg-[#E11D48] disabled:opacity-50 text-white font-semibold text-sm tabular-nums"
          >
            {busy ? 'Processing...' : `Add ${formatUZS(Math.round(effectiveAmount || 0))} via ${method}`}
          </button>
        )}
        </form>
      </div>
    </div>
  );
};

interface ProfileModalProps {
  user: User;
  onClose: () => void;
  onSave: (fullName: string, phone: string) => Promise<void>;
}

export const ProfileModal: React.FC<ProfileModalProps> = ({ user, onClose, onSave }) => {
  const { t } = useI18n();
  useEscapeClose(onClose);
  const [fullName, setFullName] = useState(user.full_name);
  const [phone, setPhone] = useState(user.phone || '+998 90 ');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [curPw, setCurPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [pwBusy, setPwBusy] = useState(false);
  const [pwMsg, setPwMsg] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const handlePasswordChange = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwBusy(true);
    setPwMsg(null);
    try {
      await apiFetch('/api/auth/change-password', {
        method: 'POST',
        body: JSON.stringify({ current_password: curPw, new_password: newPw }),
      });
      setCurPw('');
      setNewPw('');
      setPwMsg({ type: 'ok', text: 'Password updated successfully.' });
    } catch (err: any) {
      setPwMsg({ type: 'err', text: err.message || 'Could not change password.' });
    } finally {
      setPwBusy(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onSave(fullName.trim(), phone.trim());
      setSaved(true);
      setTimeout(() => onClose(), 700);
    } catch (err: any) {
      setError(err.message || 'Could not update profile.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      onClick={onClose}
      className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="bg-[#121216] rounded-xl border border-zinc-800 max-w-md w-full p-6 shadow-2xl"
      >
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <Settings className="w-5 h-5 text-[#FF2E54]" />
            <h3 className="font-display font-bold text-lg text-white">{t('editProfile')}</h3>
          </div>
          <button onClick={onClose} className="text-zinc-500 hover:text-white" aria-label="Close">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-3 rounded-md bg-zinc-900 border border-zinc-800 mb-4 text-xs flex items-center justify-between">
          <div>
            <div className="font-semibold text-white">@{user.username}</div>
            <div className="text-zinc-400">{user.email}</div>
          </div>
          <span className="px-2 py-0.5 rounded bg-zinc-800 text-zinc-300 font-semibold text-[10px] uppercase">
            {user.role}
          </span>
        </div>

        {error && (
          <div className="mb-3 p-3 rounded-md bg-rose-950/60 border border-rose-800 text-xs text-rose-200 flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0 text-[#FF2E54]" />
            <span>{error}</span>
          </div>
        )}

        {saved ? (
          <div className="py-2.5 rounded-md bg-emerald-950/60 border border-emerald-800 text-emerald-300 text-sm font-semibold flex items-center justify-center gap-2">
            <CheckCircle2 className="w-4 h-4" />
            <span>Profile saved</span>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-3.5 text-sm">
            <div>
              <label className="block text-xs font-medium text-zinc-400 mb-1">Full Name</label>
              <input
                type="text"
                required
                minLength={2}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="w-full h-10 px-3 rounded-md bg-zinc-900 border border-zinc-800 text-white focus:border-zinc-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-zinc-400 mb-1">Phone Number</label>
              <input
                type="text"
                required
                minLength={5}
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                className="w-full h-10 px-3 rounded-md bg-zinc-900 border border-zinc-800 text-white focus:border-zinc-500 focus:outline-none"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={onClose}
                className="px-4 py-2 rounded-md border border-zinc-800 text-xs font-semibold text-zinc-300 hover:bg-zinc-800"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={busy}
                className="px-5 py-2 rounded-md bg-[#FF2E54] hover:bg-[#E11D48] text-white text-xs font-semibold disabled:opacity-50"
              >
                {busy ? 'Saving...' : 'Save Changes'}
              </button>
            </div>
          </form>
        )}

        {/* Password Security Section */}
        <div className="mt-5 pt-5 border-t border-zinc-800">
          <h4 className="text-xs font-semibold text-zinc-300 mb-2.5 flex items-center gap-1.5">
            <Lock className="w-3.5 h-3.5 text-zinc-400" />
            <span>Change Password</span>
          </h4>
          {pwMsg && (
            <div
              className={`mb-2.5 p-2.5 rounded text-xs ${
                pwMsg.type === 'ok'
                  ? 'bg-emerald-950/50 border border-emerald-800 text-emerald-300'
                  : 'bg-rose-950/60 border border-rose-800 text-rose-200'
              }`}
            >
              {pwMsg.text}
            </div>
          )}
          <form onSubmit={handlePasswordChange} className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
            <input
              type="password"
              required
              value={curPw}
              onChange={(e) => setCurPw(e.target.value)}
              placeholder="Current password"
              className="h-9 px-3 rounded bg-zinc-900 border border-zinc-800 text-white placeholder:text-zinc-600 focus:border-zinc-500 focus:outline-none"
            />
            <input
              type="password"
              required
              minLength={6}
              value={newPw}
              onChange={(e) => setNewPw(e.target.value)}
              placeholder="New password (6+ chars)"
              className="h-9 px-3 rounded bg-zinc-900 border border-zinc-800 text-white placeholder:text-zinc-600 focus:border-zinc-500 focus:outline-none"
            />
            <button
              type="submit"
              disabled={pwBusy}
              className="sm:col-span-2 h-8 rounded border border-zinc-700 bg-zinc-900 hover:bg-zinc-800 text-zinc-200 font-semibold disabled:opacity-50"
            >
              {pwBusy ? 'Updating...' : 'Update Password'}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
};
