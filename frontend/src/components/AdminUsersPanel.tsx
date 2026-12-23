import React, { useEffect, useState } from 'react';
import {
  Users,
  UserPlus,
  Search,
  Shield,
  Ban,
  CheckCircle2,
  KeyRound,
  Wallet,
  X,
  AlertTriangle,
} from 'lucide-react';
import { apiFetch, formatUZS } from '../api';
import type { User, UserRole } from '../types';

interface AdminUserRow {
  user_id: number;
  username: string;
  full_name: string;
  email: string;
  phone: string;
  role: UserRole;
  wallet_balance: number;
  is_active: number;
  created_at: string;
  order_count: number;
  ticket_count: number;
  loyalty_points: number;
}

interface AdminUsersSummary {
  total: number;
  admins: number;
  organizers: number;
  customers: number;
  suspended: number;
}

interface AdminUsersPanelProps {
  currentUser: User;
  onFeedback: (fb: { type: 'ok' | 'err'; text: string }) => void;
}

export const AdminUsersPanel: React.FC<AdminUsersPanelProps> = ({ currentUser, onFeedback }) => {
  const [rows, setRows] = useState<AdminUserRow[]>([]);
  const [summary, setSummary] = useState<AdminUsersSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<string>('');
  const [busyId, setBusyId] = useState<number | null>(null);

  // Provision new account modal
  const [createOpen, setCreateOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [createErr, setCreateErr] = useState<string | null>(null);
  const [newUser, setNewUser] = useState({
    username: '',
    full_name: '',
    email: '',
    phone: '+998 90 ',
    password: '',
    role: 'ORGANIZER' as UserRole,
    wallet_balance: 0,
  });

  // Wallet / Password modal
  const [walletTarget, setWalletTarget] = useState<AdminUserRow | null>(null);
  const [walletDelta, setWalletDelta] = useState(500000);
  const [walletReason, setWalletReason] = useState('Promotional credit / balance adjustment');
  const [resetTarget, setResetTarget] = useState<AdminUserRow | null>(null);
  const [resetPassword, setResetPassword] = useState('');

  const loadUsers = async () => {
    setLoading(true);
    try {
      const qs = new URLSearchParams();
      if (search.trim()) qs.set('search', search.trim());
      if (roleFilter) qs.set('role', roleFilter);
      if (statusFilter) qs.set('status', statusFilter);
      const res = await apiFetch<{ users: AdminUserRow[]; summary: AdminUsersSummary }>(
        `/api/admin/users${qs.toString() ? `?${qs.toString()}` : ''}`
      );
      setRows(res.users);
      setSummary(res.summary);
    } catch (err: any) {
      onFeedback({ type: 'err', text: err.message });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const t = window.setTimeout(() => {
      loadUsers();
    }, 180);
    return () => window.clearTimeout(t);
  }, [search, roleFilter, statusFilter]);

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    setCreateErr(null);
    try {
      const created = await apiFetch<AdminUserRow>('/api/admin/users', {
        method: 'POST',
        body: JSON.stringify({
          ...newUser,
          wallet_balance: Number(newUser.wallet_balance) || 0,
        }),
      });
      setCreateOpen(false);
      setNewUser({
        username: '',
        full_name: '',
        email: '',
        phone: '+998 90 ',
        password: '',
        role: 'ORGANIZER',
        wallet_balance: 0,
      });
      onFeedback({
        type: 'ok',
        text: `Provisioned ${created.role} account @${created.username} (${created.full_name}).`,
      });
      await loadUsers();
    } catch (err: any) {
      setCreateErr(err.message);
    } finally {
      setCreating(false);
    }
  };

  const handleRoleChange = async (target: AdminUserRow, nextRole: UserRole) => {
    if (target.role === nextRole) return;
    setBusyId(target.user_id);
    try {
      await apiFetch(`/api/admin/users/${target.user_id}`, {
        method: 'PATCH',
        body: JSON.stringify({ role: nextRole }),
      });
      onFeedback({ type: 'ok', text: `Updated @${target.username} role to ${nextRole}.` });
      await loadUsers();
    } catch (err: any) {
      onFeedback({ type: 'err', text: err.message });
    } finally {
      setBusyId(null);
    }
  };

  const handleToggleStatus = async (target: AdminUserRow) => {
    setBusyId(target.user_id);
    const nextActive = target.is_active ? 0 : 1;
    try {
      await apiFetch(`/api/admin/users/${target.user_id}`, {
        method: 'PATCH',
        body: JSON.stringify({ is_active: nextActive }),
      });
      onFeedback({
        type: 'ok',
        text: nextActive
          ? `Reactivated account @${target.username}.`
          : `Suspended account @${target.username}. Active sessions immediately revoked.`,
      });
      await loadUsers();
    } catch (err: any) {
      onFeedback({ type: 'err', text: err.message });
    } finally {
      setBusyId(null);
    }
  };

  const handleWalletAdjust = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!walletTarget) return;
    setBusyId(walletTarget.user_id);
    try {
      const res = await apiFetch<{ username: string; wallet_balance: number }>(
        `/api/admin/users/${walletTarget.user_id}/wallet`,
        {
          method: 'POST',
          body: JSON.stringify({ delta_uzs: Number(walletDelta), reason: walletReason }),
        }
      );
      onFeedback({
        type: 'ok',
        text: `Adjusted @${res.username} wallet -> ${formatUZS(res.wallet_balance)}.`,
      });
      setWalletTarget(null);
      await loadUsers();
    } catch (err: any) {
      onFeedback({ type: 'err', text: err.message });
    } finally {
      setBusyId(null);
    }
  };

  const handleResetPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!resetTarget) return;
    setBusyId(resetTarget.user_id);
    try {
      await apiFetch(`/api/admin/users/${resetTarget.user_id}`, {
        method: 'PATCH',
        body: JSON.stringify({ new_password: resetPassword }),
      });
      onFeedback({ type: 'ok', text: `Password reset cleanly for @${resetTarget.username}.` });
      setResetTarget(null);
      setResetPassword('');
    } catch (err: any) {
      onFeedback({ type: 'err', text: err.message });
    } finally {
      setBusyId(null);
    }
  };

  return (
    <section className="space-y-5">
      {/* Role Breakdown Summary Strip */}
      {summary && (
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
          {[
            { label: 'Total Accounts', value: summary.total, cls: 'text-white' },
            { label: 'Admins', value: summary.admins, cls: 'text-[#FF2E54]' },
            { label: 'Organizers', value: summary.organizers, cls: 'text-amber-400' },
            { label: 'Customers', value: summary.customers, cls: 'text-emerald-400' },
            { label: 'Suspended', value: summary.suspended, cls: 'text-zinc-400' },
          ].map((c) => (
            <div key={c.label} className="bg-[#121216] rounded-lg border border-zinc-800 px-4 py-3">
              <div className="text-[11px] text-zinc-500 uppercase font-semibold">{c.label}</div>
              <div className={`font-display font-extrabold text-xl mt-0.5 tabular-nums ${c.cls}`}>{c.value}</div>
            </div>
          ))}
        </div>
      )}

      {/* Toolbar */}
      <div className="bg-[#121216] rounded-lg border border-zinc-800 p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5 flex-1">
          <div className="relative flex-1 min-w-[200px] max-w-sm">
            <Search className="w-3.5 h-3.5 text-zinc-500 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search name, @username, email, phone..."
              className="w-full h-9 pl-8 pr-3 rounded-md bg-zinc-900 border border-zinc-800 text-xs text-white placeholder:text-zinc-500 focus:border-zinc-500 focus:outline-none"
            />
          </div>
          <select
            value={roleFilter}
            onChange={(e) => setRoleFilter(e.target.value)}
            aria-label="Filter by role"
            className="h-9 px-3 rounded-md bg-zinc-900 border border-zinc-800 text-xs text-zinc-200 focus:outline-none"
          >
            <option value="">All Roles</option>
            <option value="ADMIN">ADMIN</option>
            <option value="ORGANIZER">ORGANIZER</option>
            <option value="CUSTOMER">CUSTOMER</option>
          </select>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            aria-label="Filter by status"
            className="h-9 px-3 rounded-md bg-zinc-900 border border-zinc-800 text-xs text-zinc-200 focus:outline-none"
          >
            <option value="">All Statuses</option>
            <option value="active">Active</option>
            <option value="suspended">Suspended</option>
          </select>
        </div>
        <button
          onClick={() => {
            setCreateErr(null);
            setCreateOpen(true);
          }}
          className="inline-flex items-center justify-center gap-1.5 px-4 h-9 rounded-md bg-[#FF2E54] hover:bg-[#E11D48] text-white text-xs font-semibold shrink-0"
        >
          <UserPlus className="w-3.5 h-3.5" />
          <span>Provision Account</span>
        </button>
      </div>

      {/* Users Table */}
      <div className="bg-[#121216] rounded-lg border border-zinc-800 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-zinc-900/90 border-b border-zinc-800 text-zinc-400 uppercase text-[10px]">
              <tr>
                <th className="px-4 py-3 font-semibold">User</th>
                <th className="px-4 py-3 font-semibold">Role</th>
                <th className="px-4 py-3 font-semibold">Status</th>
                <th className="px-4 py-3 font-semibold text-right">Wallet</th>
                <th className="px-4 py-3 font-semibold text-right">Orders / Passes</th>
                <th className="px-4 py-3 font-semibold">Joined</th>
                <th className="px-4 py-3 font-semibold text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-800/80">
              {loading && rows.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-zinc-500">
                    Loading platform accounts...
                  </td>
                </tr>
              ) : rows.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-zinc-500">
                    No matching accounts found.
                  </td>
                </tr>
              ) : (
                rows.map((u) => {
                  const isSelf = u.user_id === currentUser.user_id;
                  return (
                    <tr key={u.user_id} className={`hover:bg-zinc-900/40 ${!u.is_active ? 'opacity-65' : ''}`}>
                      <td className="px-4 py-3">
                        <div className="font-semibold text-white flex items-center gap-1.5">
                          <span>{u.full_name}</span>
                          {isSelf && (
                            <span className="text-[10px] px-1.5 py-0.5 rounded bg-zinc-800 text-zinc-300 font-mono">
                              YOU
                            </span>
                          )}
                        </div>
                        <div className="text-[11px] text-zinc-400 font-mono">
                          @{u.username} · {u.email}
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <select
                          disabled={isSelf || busyId === u.user_id}
                          value={u.role}
                          onChange={(e) => handleRoleChange(u, e.target.value as UserRole)}
                          className={`px-2 py-1 rounded border text-[11px] font-semibold bg-zinc-900 focus:outline-none disabled:opacity-60 ${
                            u.role === 'ADMIN'
                              ? 'border-[#FF2E54]/60 text-[#FF2E54]'
                              : u.role === 'ORGANIZER'
                              ? 'border-amber-500/50 text-amber-300'
                              : 'border-zinc-700 text-zinc-200'
                          }`}
                        >
                          <option value="CUSTOMER">CUSTOMER</option>
                          <option value="ORGANIZER">ORGANIZER</option>
                          <option value="ADMIN">ADMIN</option>
                        </select>
                      </td>
                      <td className="px-4 py-3">
                        {u.is_active ? (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-emerald-950/60 border border-emerald-800/70 text-emerald-300 text-[10px] font-semibold">
                            ACTIVE
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-rose-950/60 border border-rose-800/70 text-rose-300 text-[10px] font-semibold">
                            SUSPENDED
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-right font-mono tabular-nums text-zinc-200">
                        {formatUZS(u.wallet_balance)}
                      </td>
                      <td className="px-4 py-3 text-right font-mono tabular-nums text-zinc-400">
                        {u.order_count} / {u.ticket_count}
                      </td>
                      <td className="px-4 py-3 font-mono text-[11px] text-zinc-500">
                        {u.created_at.slice(0, 10)}
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex items-center justify-end gap-1.5">
                          <button
                            type="button"
                            onClick={() => {
                              setWalletTarget(u);
                              setWalletDelta(500000);
                              setWalletReason('Admin promotional credit');
                            }}
                            title="Adjust Wallet"
                            className="p-1.5 rounded bg-zinc-900 border border-zinc-800 hover:border-emerald-500/60 text-zinc-300 hover:text-emerald-300"
                          >
                            <Wallet className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setResetTarget(u);
                              setResetPassword('');
                            }}
                            title="Reset Password"
                            className="p-1.5 rounded bg-zinc-900 border border-zinc-800 hover:border-amber-500/60 text-zinc-300 hover:text-amber-300"
                          >
                            <KeyRound className="w-3.5 h-3.5" />
                          </button>
                          {!isSelf && (
                            <button
                              type="button"
                              disabled={busyId === u.user_id}
                              onClick={() => handleToggleStatus(u)}
                              title={u.is_active ? 'Suspend Account' : 'Reactivate Account'}
                              className={`p-1.5 rounded border transition-colors ${
                                u.is_active
                                  ? 'bg-zinc-900 border-zinc-800 hover:border-[#FF2E54] text-zinc-300 hover:text-[#FF2E54]'
                                  : 'bg-emerald-950/60 border-emerald-800 text-emerald-300 hover:bg-emerald-900/60'
                              }`}
                            >
                              {u.is_active ? <Ban className="w-3.5 h-3.5" /> : <CheckCircle2 className="w-3.5 h-3.5" />}
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Provision New Staff / Customer Account Modal */}
      {createOpen && (
        <div
          onClick={() => setCreateOpen(false)}
          className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="bg-[#121216] rounded-xl border border-zinc-800 max-w-md w-full p-6 shadow-2xl"
          >
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2">
                <Shield className="w-4 h-4 text-[#FF2E54]" />
                <h3 className="font-display font-bold text-lg text-white">Provision Account</h3>
              </div>
              <button onClick={() => setCreateOpen(false)} className="text-zinc-500 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>

            {createErr && (
              <div className="mb-3 p-3 rounded bg-rose-950/60 border border-rose-800 text-xs text-rose-200 flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0 text-[#FF2E54]" />
                <span>{createErr}</span>
              </div>
            )}

            <form onSubmit={handleCreateUser} className="space-y-3 text-xs">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-zinc-400 mb-1">Username</label>
                  <input
                    required
                    minLength={3}
                    value={newUser.username}
                    onChange={(e) => setNewUser({ ...newUser, username: e.target.value })}
                    placeholder="humo_manager"
                    className="w-full h-9 px-3 rounded bg-zinc-900 border border-zinc-800 text-white focus:border-zinc-500 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-zinc-400 mb-1">Role</label>
                  <select
                    value={newUser.role}
                    onChange={(e) => setNewUser({ ...newUser, role: e.target.value as UserRole })}
                    className="w-full h-9 px-3 rounded bg-zinc-900 border border-zinc-800 text-white"
                  >
                    <option value="ORGANIZER">ORGANIZER</option>
                    <option value="ADMIN">ADMIN</option>
                    <option value="CUSTOMER">CUSTOMER</option>
                  </select>
                </div>
              </div>
              <div>
                <label className="block text-zinc-400 mb-1">Full Name</label>
                <input
                  required
                  value={newUser.full_name}
                  onChange={(e) => setNewUser({ ...newUser, full_name: e.target.value })}
                  placeholder="Shuhrat Karimov"
                  className="w-full h-9 px-3 rounded bg-zinc-900 border border-zinc-800 text-white focus:border-zinc-500 focus:outline-none"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-zinc-400 mb-1">Email</label>
                  <input
                    type="email"
                    required
                    value={newUser.email}
                    onChange={(e) => setNewUser({ ...newUser, email: e.target.value })}
                    placeholder="staff@stagepass.uz"
                    className="w-full h-9 px-3 rounded bg-zinc-900 border border-zinc-800 text-white focus:border-zinc-500 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-zinc-400 mb-1">Phone</label>
                  <input
                    required
                    value={newUser.phone}
                    onChange={(e) => setNewUser({ ...newUser, phone: e.target.value })}
                    className="w-full h-9 px-3 rounded bg-zinc-900 border border-zinc-800 text-white focus:border-zinc-500 focus:outline-none"
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-zinc-400 mb-1">Initial Password</label>
                  <input
                    type="password"
                    required
                    minLength={6}
                    value={newUser.password}
                    onChange={(e) => setNewUser({ ...newUser, password: e.target.value })}
                    placeholder="Min 6 chars"
                    className="w-full h-9 px-3 rounded bg-zinc-900 border border-zinc-800 text-white focus:border-zinc-500 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-zinc-400 mb-1">Starting Wallet (UZS)</label>
                  <input
                    type="number"
                    min={0}
                    step={50000}
                    value={newUser.wallet_balance}
                    onChange={(e) => setNewUser({ ...newUser, wallet_balance: Number(e.target.value) })}
                    className="w-full h-9 px-3 rounded bg-zinc-900 border border-zinc-800 text-white tabular-nums focus:border-zinc-500 focus:outline-none"
                  />
                </div>
              </div>
              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setCreateOpen(false)}
                  className="px-4 py-2 rounded border border-zinc-800 text-zinc-300 hover:bg-zinc-800"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={creating}
                  className="px-5 py-2 rounded bg-[#FF2E54] hover:bg-[#E11D48] text-white font-semibold disabled:opacity-50"
                >
                  {creating ? 'Creating...' : 'Create Account'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Wallet Adjust Modal */}
      {walletTarget && (
        <div
          onClick={() => setWalletTarget(null)}
          className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="bg-[#121216] rounded-xl border border-zinc-800 max-w-sm w-full p-5 shadow-2xl"
          >
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-display font-bold text-base text-white">Adjust Wallet · @{walletTarget.username}</h3>
              <button onClick={() => setWalletTarget(null)} className="text-zinc-500 hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </div>
            <p className="text-xs text-zinc-400 mb-3">
              Current balance: <strong className="text-white">{formatUZS(walletTarget.wallet_balance)}</strong>
            </p>
            <form onSubmit={handleWalletAdjust} className="space-y-3 text-xs">
              <div>
                <label className="block text-zinc-400 mb-1">Delta (UZS — positive to credit, negative to debit)</label>
                <input
                  type="number"
                  required
                  step={10000}
                  value={walletDelta}
                  onChange={(e) => setWalletDelta(Number(e.target.value))}
                  className="w-full h-9 px-3 rounded bg-zinc-900 border border-zinc-800 text-white tabular-nums"
                />
              </div>
              <div>
                <label className="block text-zinc-400 mb-1">Audit Reason</label>
                <input
                  type="text"
                  required
                  minLength={3}
                  value={walletReason}
                  onChange={(e) => setWalletReason(e.target.value)}
                  className="w-full h-9 px-3 rounded bg-zinc-900 border border-zinc-800 text-white"
                />
              </div>
              <div className="flex justify-end gap-2 pt-1">
                <button type="button" onClick={() => setWalletTarget(null)} className="px-3 py-1.5 rounded border border-zinc-800 text-zinc-300">
                  Cancel
                </button>
                <button type="submit" className="px-4 py-1.5 rounded bg-emerald-500 hover:bg-emerald-400 text-zinc-950 font-semibold">
                  Apply Adjustment
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Password Reset Modal */}
      {resetTarget && (
        <div
          onClick={() => setResetTarget(null)}
          className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="bg-[#121216] rounded-xl border border-zinc-800 max-w-sm w-full p-5 shadow-2xl"
          >
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-display font-bold text-base text-white">Reset Password · @{resetTarget.username}</h3>
              <button onClick={() => setResetTarget(null)} className="text-zinc-500 hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </div>
            <form onSubmit={handleResetPassword} className="space-y-3 text-xs">
              <div>
                <label className="block text-zinc-400 mb-1">New Password (min 6 chars)</label>
                <input
                  type="password"
                  required
                  minLength={6}
                  value={resetPassword}
                  onChange={(e) => setResetPassword(e.target.value)}
                  placeholder="Enter new password"
                  className="w-full h-9 px-3 rounded bg-zinc-900 border border-zinc-800 text-white"
                />
              </div>
              <div className="flex justify-end gap-2 pt-1">
                <button type="button" onClick={() => setResetTarget(null)} className="px-3 py-1.5 rounded border border-zinc-800 text-zinc-300">
                  Cancel
                </button>
                <button type="submit" className="px-4 py-1.5 rounded bg-amber-400 hover:bg-amber-300 text-zinc-950 font-semibold">
                  Reset Password
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </section>
  );
};
