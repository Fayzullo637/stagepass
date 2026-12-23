import React, { useEffect, useState } from 'react';
import {
  Ticket,
  Calendar,
  MapPin,
  RotateCcw,
  CheckCircle2,
  AlertTriangle,
  Wallet,
  Send,
  Printer,
  Receipt,
  X,
  ArrowUpCircle,
  Repeat,
  Users,
  Award,
} from 'lucide-react';
import type {
  LoyaltyInfo,
  OrderHistoryItem,
  SeatItem,
  SplitGroupItem,
  TicketItem,
  User,
} from '../types';
import { apiFetch, formatUZS, parseEventDateBadge } from '../api';
import { QrCodeSvg } from './QrCodeSvg';
import { useI18n } from '../i18n';

interface MyTicketsViewProps {
  user: User | null;
  onRefreshUser: () => Promise<void>;
  onOpenEvent: (eventId: number) => void;
  onBrowseEvents: () => void;
  onOpenWallet: () => void;
  onRequireAuth: () => void;
}

export const MyTicketsView: React.FC<MyTicketsViewProps> = ({
  user,
  onRefreshUser,
  onOpenEvent,
  onBrowseEvents,
  onOpenWallet,
  onRequireAuth,
}) => {
  const { t } = useI18n();
  const [sectionTab, setSectionTab] = useState<'passes' | 'splits' | 'orders' | 'loyalty'>('passes');
  const [tickets, setTickets] = useState<TicketItem[]>([]);
  const [orders, setOrders] = useState<OrderHistoryItem[]>([]);
  const [splits, setSplits] = useState<SplitGroupItem[]>([]);
  const [loyalty, setLoyalty] = useState<LoyaltyInfo | null>(null);
  const [friendsDir, setFriendsDir] = useState<Array<{ username: string; full_name: string }>>([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState<'ALL' | 'VALID' | 'USED' | 'REFUNDED'>('ALL');
  const [busyId, setBusyId] = useState<number | null>(null);
  const [notice, setNotice] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  // Modals
  const [printPass, setPrintPass] = useState<TicketItem | null>(null);
  const [holoTilt, setHoloTilt] = useState<{ rx: number; ry: number; gx: number; gy: number }>({
    rx: 0,
    ry: 0,
    gx: 50,
    gy: 50,
  });
  const [transferPass, setTransferPass] = useState<TicketItem | null>(null);
  const [confirmRefundPass, setConfirmRefundPass] = useState<TicketItem | null>(null);
  const [recipientInput, setRecipientInput] = useState('');
  const [transferring, setTransferring] = useState(false);
  const [transferError, setTransferError] = useState<string | null>(null);

  // List for Resale Modal
  const [resalePass, setResalePass] = useState<TicketItem | null>(null);
  const [resalePriceInput, setResalePriceInput] = useState<string>('');
  const [resaleBusy, setResaleBusy] = useState(false);
  const [resaleError, setResaleError] = useState<string | null>(null);

  // 1-Click Seat Upgrade Modal
  const [upgradePass, setUpgradePass] = useState<TicketItem | null>(null);
  const [upgradeSeats, setUpgradeSeats] = useState<SeatItem[]>([]);
  const [upgradeLoading, setUpgradeLoading] = useState(false);
  const [upgradeBusySeat, setUpgradeBusySeat] = useState<number | null>(null);
  const [upgradeError, setUpgradeError] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setPrintPass(null);
        setTransferPass(null);
        setConfirmRefundPass(null);
        setResalePass(null);
        setUpgradePass(null);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const loadData = async () => {
    if (!user) {
      setTickets([]);
      setOrders([]);
      setSplits([]);
      setLoyalty(null);
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const [tRes, oRes, sRes, lRes] = await Promise.all([
        apiFetch<TicketItem[]>('/api/my-tickets'),
        apiFetch<OrderHistoryItem[]>('/api/my-orders'),
        apiFetch<SplitGroupItem[]>('/api/splits/mine'),
        apiFetch<LoyaltyInfo>('/api/loyalty/me'),
      ]);
      setTickets(tRes);
      setOrders(oRes);
      setSplits(sRes);
      setLoyalty(lRes);
    } catch (err: any) {
      setNotice({ type: 'err', text: err.message });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    if (user) {
      apiFetch<Array<{ username: string; full_name: string; role: string }>>('/api/users/directory')
        .then((list) => setFriendsDir(list.filter((u) => u.role === 'CUSTOMER')))
        .catch(() => {});
    }
  }, [user?.user_id]);

  if (!user) {
    return (
      <main className="max-w-lg mx-auto px-4 py-20 text-center">
        <div className="bg-[#121216] rounded-lg border border-zinc-800 p-8">
          <Ticket className="w-9 h-9 text-[#FF2E54] mx-auto mb-3" />
          <h1 className="font-display font-bold text-2xl text-white">Sign in to view your tickets</h1>
          <p className="text-sm text-zinc-400 mt-2">
            Access QR passes, upgrade seats, list on Verified Resale, or manage group split-bills.
          </p>
          <button
            onClick={onRequireAuth}
            className="mt-6 px-6 py-2.5 rounded-md bg-[#FF2E54] hover:bg-[#E11D48] text-white text-sm font-semibold"
          >
            Sign In
          </button>
        </div>
      </main>
    );
  }

  const handleRefund = async (t: TicketItem) => {
    setBusyId(t.ticket_id);
    setConfirmRefundPass(null);
    setNotice(null);
    try {
      const res = await apiFetch<any>(`/api/tickets/${t.ticket_id}/refund`, {
        method: 'POST',
        body: JSON.stringify({ simulate_failure: false }),
      });
      setNotice({
        type: 'ok',
        text: `Pass ${res.ticket_code} refunded (+${formatUZS(res.refunded_amount)} returned to wallet). Waitlist notified automatically.`,
      });
      await Promise.all([loadData(), onRefreshUser()]);
    } catch (err: any) {
      setNotice({ type: 'err', text: err.message });
    } finally {
      setBusyId(null);
    }
  };

  const handleTransfer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!transferPass || !recipientInput.trim()) return;
    setTransferring(true);
    setTransferError(null);
    setNotice(null);
    try {
      const res = await apiFetch<any>(`/api/tickets/${transferPass.ticket_id}/transfer`, {
        method: 'POST',
        body: JSON.stringify({ recipient: recipientInput.trim() }),
      });
      setTransferPass(null);
      setRecipientInput('');
      setNotice({
        type: 'ok',
        text: `Transferred ${res.ticket_code} to ${res.recipient_name} (@${res.recipient_username}).`,
      });
      await Promise.all([loadData(), onRefreshUser()]);
    } catch (err: any) {
      setTransferError(err.message || 'Transfer failed.');
    } finally {
      setTransferring(false);
    }
  };

  const openResaleModal = (t: TicketItem) => {
    setResalePass(t);
    setResalePriceInput(String(Math.round((t.price_paid * 1.1) / 1000) * 1000));
    setResaleError(null);
  };

  const handleListResale = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!resalePass) return;
    setResaleBusy(true);
    setResaleError(null);
    try {
      const price = Number(resalePriceInput);
      await apiFetch(`/api/tickets/${resalePass.ticket_id}/resale`, {
        method: 'POST',
        body: JSON.stringify({ asking_price: price }),
      });
      setResalePass(null);
      setNotice({
        type: 'ok',
        text: `Listed ${resalePass.ticket_code} on Verified Resale Exchange for ${formatUZS(price)}.`,
      });
      await loadData();
    } catch (err: any) {
      setResaleError(err.message);
    } finally {
      setResaleBusy(false);
    }
  };

  const handleCancelResale = async (t: TicketItem) => {
    if (!t.resale_listing_id) return;
    setBusyId(t.ticket_id);
    try {
      await apiFetch(`/api/resale/${t.resale_listing_id}`, { method: 'DELETE' });
      setNotice({ type: 'ok', text: `Removed ${t.ticket_code} from Resale Market.` });
      await loadData();
    } catch (err: any) {
      setNotice({ type: 'err', text: err.message });
    } finally {
      setBusyId(null);
    }
  };

  const openUpgradeModal = async (t: TicketItem) => {
    setUpgradePass(t);
    setUpgradeError(null);
    setUpgradeLoading(true);
    try {
      const res = await apiFetch<{ seats: SeatItem[] }>(`/api/events/${t.event_id}/seats`);
      const higher = res.seats.filter(
        (s) => s.seat_status === 'AVAILABLE' && s.hold_status !== 'OTHER' && s.seat_price > t.price_paid
      );
      setUpgradeSeats(higher);
    } catch (err: any) {
      setUpgradeError(err.message);
    } finally {
      setUpgradeLoading(false);
    }
  };

  const handleConfirmUpgrade = async (newSeat: SeatItem) => {
    if (!upgradePass) return;
    setUpgradeBusySeat(newSeat.seat_id);
    setUpgradeError(null);
    try {
      const res = await apiFetch<any>(`/api/tickets/${upgradePass.ticket_id}/upgrade`, {
        method: 'POST',
        body: JSON.stringify({ new_seat_id: newSeat.seat_id }),
      });
      setUpgradePass(null);
      setNotice({
        type: 'ok',
        text: `Upgraded ${res.ticket_code} to ${res.new_section} Row ${res.new_row} #${res.new_seat_number} (paid +${formatUZS(res.difference_paid)} difference).`,
      });
      await Promise.all([loadData(), onRefreshUser()]);
    } catch (err: any) {
      setUpgradeError(err.message);
    } finally {
      setUpgradeBusySeat(null);
    }
  };

  const handleSplitAction = async (splitId: number, action: 'pay' | 'decline') => {
    setBusyId(splitId);
    setNotice(null);
    try {
      const res = await apiFetch<any>(`/api/splits/${splitId}/${action}`, { method: 'POST' });
      setNotice({
        type: 'ok',
        text:
          action === 'pay'
            ? res.completed
              ? 'Final share paid! Group tickets are now active in Passes.'
              : 'Your share is paid! Waiting on remaining friends.'
            : 'Split invite declined and held seats released.',
      });
      await Promise.all([loadData(), onRefreshUser()]);
    } catch (err: any) {
      setNotice({ type: 'err', text: err.message });
    } finally {
      setBusyId(null);
    }
  };

  const filtered = tickets.filter((t) => (filter === 'ALL' ? true : t.ticket_status === filter));
  const validCount = tickets.filter((t) => t.ticket_status === 'VALID').length;
  const refundedCount = tickets.filter((t) => t.ticket_status === 'REFUNDED').length;
  const pendingSplitsCount = splits.filter((s) => s.status === 'PENDING').length;

  return (
    <main className="max-w-[1180px] mx-auto px-4 sm:px-6 py-8 pb-20">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-8">
        <div>
          <h1 className="font-display font-extrabold text-3xl tracking-tight text-white">{t('myTickets')}</h1>
          <p className="text-sm text-zinc-400 mt-1">
            {validCount} active {validCount === 1 ? 'pass' : 'passes'} — {loyalty?.tier || 'BRONZE'} Club ({loyalty?.points ?? 0} pts)
          </p>
        </div>

        <button
          onClick={onOpenWallet}
          className="inline-flex items-center gap-3 px-4 py-2.5 rounded-md bg-[#121216] hover:bg-zinc-900 border border-zinc-800 transition-colors text-left"
        >
          <Wallet className="w-4 h-4 text-emerald-400" />
          <div>
            <div className="text-[11px] text-zinc-500">{t('wallet')}</div>
            <div className="text-sm font-bold text-white tabular-nums">{formatUZS(user.wallet_balance)}</div>
          </div>
          <span className="ml-2 text-xs font-semibold text-[#FF2E54]">+ {t('topUp')}</span>
        </button>
      </div>

      {/* 4 Clean Underline Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-4 mb-6 border-b border-zinc-800">
        <div className="flex items-center gap-6 overflow-x-auto -mb-px">
          <button
            onClick={() => setSectionTab('passes')}
            className={`pb-3 text-sm font-semibold border-b-2 transition-colors inline-flex items-center gap-2 whitespace-nowrap ${
              sectionTab === 'passes' ? 'border-white text-white' : 'border-transparent text-zinc-500 hover:text-zinc-200'
            }`}
          >
            <Ticket className="w-4 h-4" />
            <span>{t('passes')} ({tickets.length})</span>
          </button>
          <button
            onClick={() => setSectionTab('splits')}
            className={`pb-3 text-sm font-semibold border-b-2 transition-colors inline-flex items-center gap-2 whitespace-nowrap ${
              sectionTab === 'splits' ? 'border-white text-white' : 'border-transparent text-zinc-500 hover:text-zinc-200'
            }`}
          >
            <Users className="w-4 h-4" />
            <span>{t('splitBills')} ({splits.length})</span>
            {pendingSplitsCount > 0 && (
              <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-[#FF2E54] text-white leading-none">
                {pendingSplitsCount}
              </span>
            )}
          </button>
          <button
            onClick={() => setSectionTab('orders')}
            className={`pb-3 text-sm font-semibold border-b-2 transition-colors inline-flex items-center gap-2 whitespace-nowrap ${
              sectionTab === 'orders' ? 'border-white text-white' : 'border-transparent text-zinc-500 hover:text-zinc-200'
            }`}
          >
            <Receipt className="w-4 h-4" />
            <span>{t('receipts')} ({orders.length})</span>
          </button>
          <button
            onClick={() => setSectionTab('loyalty')}
            className={`pb-3 text-sm font-semibold border-b-2 transition-colors inline-flex items-center gap-2 whitespace-nowrap ${
              sectionTab === 'loyalty' ? 'border-white text-white' : 'border-transparent text-zinc-500 hover:text-zinc-200'
            }`}
          >
            <Award className="w-4 h-4 text-amber-400" />
            <span>{t('loyalty')} ({loyalty?.points ?? 0} pts)</span>
          </button>
        </div>

        {sectionTab === 'passes' && (
          <div className="flex flex-wrap items-center gap-1.5 pb-2.5">
            {(['ALL', 'VALID', 'USED', 'REFUNDED'] as const).map((tab) => (
              <button
                key={tab}
                onClick={() => setFilter(tab)}
                className={`px-2.5 py-1 rounded text-xs font-medium border transition-colors ${
                  filter === tab
                    ? 'bg-zinc-100 text-zinc-950 border-white font-semibold'
                    : 'bg-zinc-900 text-zinc-400 border-zinc-800 hover:border-zinc-600'
                }`}
              >
                {tab === 'ALL'
                  ? t('all')
                  : tab === 'VALID'
                  ? `${t('activeFilter')} (${validCount})`
                  : tab === 'REFUNDED'
                  ? `${t('refundedFilter')} (${refundedCount})`
                  : t('checkedInFilter')}
              </button>
            ))}
          </div>
        )}
      </div>

      {notice && (
        <div
          className={`mb-6 p-3.5 rounded-md border text-sm flex items-center justify-between gap-2 ${
            notice.type === 'ok'
              ? 'bg-emerald-950/50 border-emerald-800 text-emerald-200'
              : 'bg-rose-950/60 border-rose-800 text-rose-200'
          }`}
        >
          <div className="flex items-center gap-2">
            {notice.type === 'ok' ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
            ) : (
              <AlertTriangle className="w-4 h-4 text-[#FF2E54] shrink-0" />
            )}
            <span>{notice.text}</span>
          </div>
          <button onClick={() => setNotice(null)} className="text-xs opacity-70 hover:opacity-100">
            Dismiss
          </button>
        </div>
      )}

      {/* TAB 1: DIGITAL PASSES (With 3D Holographic View, Seat Upgrade, Resale Listing, Transfer & Refund) */}
      {sectionTab === 'passes' &&
        (loading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {[1, 2].map((i) => (
              <div key={i} className="h-44 rounded-lg bg-zinc-900 animate-pulse" />
            ))}
          </div>
        ) : filtered.length === 0 ? (
          <div className="bg-[#121216] rounded-lg border border-zinc-800 p-12 text-center">
            <Ticket className="w-9 h-9 text-zinc-700 mx-auto mb-3" />
            <h2 className="font-display font-bold text-lg text-white">No passes here</h2>
            <p className="text-sm text-zinc-500 mt-1">Browse upcoming Tashkent shows to reserve seats.</p>
            <button
              onClick={onBrowseEvents}
              className="mt-5 px-5 py-2.5 rounded-md bg-[#FF2E54] hover:bg-[#E11D48] text-white text-sm font-semibold"
            >
              Browse Events
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {filtered.map((t) => {
              const isValid = t.ticket_status === 'VALID';
              const isRefunded = t.ticket_status === 'REFUNDED';
              const isListedResale = Boolean(t.resale_listing_id);
              return (
                <article
                  key={t.ticket_id}
                  className={`bg-[#121216] rounded-lg border overflow-hidden flex flex-col transition-colors ${
                    isListedResale
                      ? 'border-purple-500/50'
                      : isRefunded
                      ? 'border-zinc-800/60 opacity-60'
                      : 'border-zinc-800 hover:border-zinc-700'
                  }`}
                >
                  <div className="flex gap-4 p-4">
                    <img
                      src={t.poster_url}
                      alt={t.event_title}
                      onClick={() => onOpenEvent(t.event_id)}
                      className="w-20 h-20 rounded object-cover shrink-0 cursor-pointer bg-zinc-900"
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2 mb-1">
                        <span className="font-mono text-[11px] text-zinc-400">
                          {t.ticket_code} / {t.order_code}
                        </span>
                        <div className="flex items-center gap-1.5">
                          {isListedResale && (
                            <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-purple-500/20 text-purple-300 border border-purple-500/40">
                              ON RESALE ({formatUZS(t.resale_asking_price || 0)})
                            </span>
                          )}
                          <span
                            className={`text-[10px] font-bold px-2 py-0.5 rounded uppercase ${
                              isValid
                                ? 'bg-emerald-950/70 text-emerald-400 border border-emerald-800/80'
                                : isRefunded
                                ? 'bg-zinc-900 text-zinc-500 border border-zinc-800'
                                : 'bg-sky-950/70 text-sky-400 border border-sky-800/80'
                            }`}
                          >
                            {t.ticket_status}
                          </span>
                        </div>
                      </div>

                      <h3
                        onClick={() => onOpenEvent(t.event_id)}
                        className="font-display font-bold text-sm sm:text-base text-white hover:text-[#FF2E54] cursor-pointer line-clamp-2 leading-snug"
                      >
                        {t.event_title}
                      </h3>

                      <div className="mt-1.5 space-y-0.5 text-xs text-zinc-400">
                        <div className="flex items-center gap-1.5">
                          <Calendar className="w-3.5 h-3.5 text-zinc-500 shrink-0" />
                          <span>{parseEventDateBadge(t.event_date).formatted}</span>
                        </div>
                        <div className="flex items-center gap-1.5">
                          <MapPin className="w-3.5 h-3.5 text-zinc-500 shrink-0" />
                          <span className="truncate">{t.venue_name}</span>
                        </div>
                      </div>
                    </div>
                  </div>

                  <div className="border-t border-dashed border-zinc-800 mx-4" />

                  <div className="p-4 flex items-center justify-between gap-3 bg-zinc-950/60 mt-auto">
                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-x-3 gap-y-2 text-xs flex-1 min-w-0">
                      <div className="col-span-2 sm:col-span-1 min-w-0">
                        <div className="text-[11px] text-zinc-500">Section</div>
                        <div className="font-semibold text-white mt-0.5 flex items-center gap-1.5">
                          <span className="w-2 h-2 rounded-full shrink-0" style={{ backgroundColor: t.color_hex }} />
                          <span className="truncate">{t.section_name}</span>
                        </div>
                      </div>
                      <div>
                        <div className="text-[11px] text-zinc-500">Seat</div>
                        <div className="font-semibold text-white mt-0.5 tabular-nums whitespace-nowrap">
                          Row {t.row_label}, #{t.seat_number}
                        </div>
                      </div>
                      <div>
                        <div className="text-[11px] text-zinc-500">Paid</div>
                        <div className="font-semibold text-white mt-0.5 tabular-nums whitespace-nowrap">
                          {formatUZS(t.price_paid)}
                        </div>
                      </div>
                    </div>

                    <button
                      onClick={() => {
                        setHoloTilt({ rx: 0, ry: 0, gx: 50, gy: 50 });
                        setPrintPass(t);
                      }}
                      className="shrink-0 bg-white p-1.5 rounded hover:opacity-90 transition-opacity"
                      title="Open 3D Holographic Pass & Print"
                    >
                      <QrCodeSvg value={`${t.ticket_code}|${t.event_code}|${t.row_label}-${t.seat_number}`} size={58} />
                    </button>
                  </div>

                  {isValid && (
                    <div className="px-4 py-2.5 bg-[#121216] border-t border-zinc-800/90 flex flex-wrap items-center justify-between gap-1.5">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <button
                          onClick={() => {
                            setHoloTilt({ rx: 0, ry: 0, gx: 50, gy: 50 });
                            setPrintPass(t);
                          }}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded border border-zinc-800 bg-zinc-900 hover:border-zinc-600 text-zinc-200 text-xs font-medium"
                        >
                          <Printer className="w-3.5 h-3.5" />
                          <span>3D / Print</span>
                        </button>
                        {t.tier_code !== 'VIP' && (
                          <button
                            onClick={() => openUpgradeModal(t)}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded border border-amber-700/60 bg-amber-950/30 hover:bg-amber-950/70 text-amber-300 text-xs font-medium"
                          >
                            <ArrowUpCircle className="w-3.5 h-3.5" />
                            <span>Upgrade</span>
                          </button>
                        )}
                        {isListedResale ? (
                          <button
                            onClick={() => handleCancelResale(t)}
                            disabled={busyId === t.ticket_id}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded border border-purple-600/60 bg-purple-950/40 hover:bg-purple-950/80 text-purple-200 text-xs font-medium"
                          >
                            <Repeat className="w-3.5 h-3.5" />
                            <span>Unlist</span>
                          </button>
                        ) : (
                          <button
                            onClick={() => openResaleModal(t)}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded border border-purple-700/60 bg-purple-950/30 hover:bg-purple-950/70 text-purple-300 text-xs font-medium"
                          >
                            <Repeat className="w-3.5 h-3.5" />
                            <span>Resale</span>
                          </button>
                        )}
                        <button
                          onClick={() => {
                            setTransferPass(t);
                            setRecipientInput('');
                            setTransferError(null);
                          }}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded border border-zinc-800 bg-zinc-900 hover:border-zinc-600 text-zinc-200 text-xs font-medium"
                        >
                          <Send className="w-3.5 h-3.5" />
                          <span>Transfer</span>
                        </button>
                      </div>
                      <button
                        onClick={() => setConfirmRefundPass(t)}
                        disabled={busyId !== null}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded border border-rose-900/70 bg-rose-950/40 hover:bg-rose-950/80 text-rose-300 text-xs font-medium transition-colors disabled:opacity-50"
                      >
                        <RotateCcw className="w-3.5 h-3.5" />
                        <span>Refund</span>
                      </button>
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        ))}

      {/* TAB 2: GROUP SPLIT BILLS */}
      {sectionTab === 'splits' && (
        <div className="space-y-4">
          {splits.length === 0 ? (
            <div className="bg-[#121216] rounded-lg border border-zinc-800 p-12 text-center">
              <Users className="w-9 h-9 text-zinc-700 mx-auto mb-3" />
              <h2 className="font-display font-bold text-lg text-white">No group split-bills yet</h2>
              <p className="text-sm text-zinc-500 mt-1">
                Select 2 or more seats on any event and toggle "Split bill with friends" to invite your crew.
              </p>
            </div>
          ) : (
            splits.map((sg) => {
              const myPending = sg.shares.find((sh) => sh.user_id === user.user_id && sh.status === 'PENDING');
              return (
                <div key={sg.split_id} className="bg-[#121216] rounded-lg border border-zinc-800 p-5">
                  <div className="flex flex-wrap items-start justify-between gap-4 pb-4 border-b border-zinc-800">
                    <div className="flex items-center gap-3.5">
                      <img src={sg.poster_url} alt={sg.event_title} className="w-16 h-12 rounded object-cover bg-zinc-900" />
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs font-bold text-sky-400">{sg.split_code}</span>
                          <span
                            className={`text-[10px] font-bold px-2 py-0.5 rounded uppercase ${
                              sg.status === 'COMPLETED'
                                ? 'bg-emerald-950/70 text-emerald-400 border border-emerald-800'
                                : sg.status === 'CANCELLED'
                                ? 'bg-zinc-900 text-zinc-500'
                                : 'bg-amber-950/70 text-amber-300 border border-amber-800'
                            }`}
                          >
                            {sg.status}
                          </span>
                        </div>
                        <h3 className="font-display font-bold text-base text-white mt-0.5">{sg.event_title}</h3>
                        <div className="text-xs text-zinc-400">
                          Organized by {sg.organizer_name} — {sg.venue_name}
                        </div>
                      </div>
                    </div>

                    {myPending && sg.status === 'PENDING' && (
                      <div className="flex items-center gap-2">
                        <button
                          disabled={busyId === sg.split_id}
                          onClick={() => handleSplitAction(sg.split_id, 'pay')}
                          className="px-4 py-2 rounded-md bg-[#FF2E54] hover:bg-[#E11D48] text-white text-xs font-semibold tabular-nums"
                        >
                          {busyId === sg.split_id ? 'Paying...' : `Pay My Share (${formatUZS(myPending.amount_due)})`}
                        </button>
                        <button
                          disabled={busyId === sg.split_id}
                          onClick={() => handleSplitAction(sg.split_id, 'decline')}
                          className="px-3 py-2 rounded-md border border-zinc-700 hover:bg-zinc-800 text-zinc-300 text-xs font-medium"
                        >
                          Decline
                        </button>
                      </div>
                    )}
                  </div>

                  <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
                    {sg.shares.map((sh) => (
                      <div key={sh.share_id} className="px-3.5 py-2.5 rounded bg-zinc-900 border border-zinc-800 flex items-center justify-between gap-2 text-xs">
                        <div className="min-w-0">
                          <div className="font-semibold text-white truncate">
                            {sh.full_name} {sh.user_id === user.user_id && <span className="text-zinc-500">(You)</span>}
                          </div>
                          <div className="text-[11px] text-zinc-400 truncate">
                            {sh.section_name} · Row {sh.row_label} #{sh.seat_number}
                          </div>
                        </div>
                        <div className="text-right shrink-0 tabular-nums">
                          <div className="font-semibold text-white">{formatUZS(sh.amount_due)}</div>
                          <div
                            className={`text-[10px] font-bold uppercase ${
                              sh.status === 'PAID'
                                ? 'text-emerald-400'
                                : sh.status === 'DECLINED'
                                ? 'text-rose-400'
                                : 'text-amber-400'
                            }`}
                          >
                            {sh.status}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              );
            })
          )}
        </div>
      )}

      {/* TAB 3: ORDER RECEIPTS */}
      {sectionTab === 'orders' &&
        (orders.length === 0 ? (
          <div className="bg-[#121216] rounded-lg border border-zinc-800 p-12 text-center">
            <Receipt className="w-9 h-9 text-zinc-700 mx-auto mb-3" />
            <h2 className="font-display font-bold text-lg text-white">No order receipts yet</h2>
            <p className="text-sm text-zinc-500 mt-1">Completed bookings and extras will appear here.</p>
            <button
              onClick={onBrowseEvents}
              className="mt-5 px-5 py-2.5 rounded-md bg-[#FF2E54] hover:bg-[#E11D48] text-white text-sm font-semibold"
            >
              Browse Events
            </button>
          </div>
        ) : (
          <div className="bg-[#121216] rounded-lg border border-zinc-800 overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-zinc-900/90 text-zinc-400 border-b border-zinc-800">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Order</th>
                    <th className="px-4 py-3 font-semibold">Show &amp; Venue</th>
                    <th className="px-4 py-3 font-semibold">Seats</th>
                    <th className="px-4 py-3 font-semibold">Promo</th>
                    <th className="px-4 py-3 font-semibold">Total Paid</th>
                    <th className="px-4 py-3 font-semibold">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800/80 tabular-nums">
                  {orders.map((o) => (
                    <tr key={o.order_id} className="hover:bg-zinc-900/50">
                      <td className="px-4 py-3 font-mono font-semibold text-white">
                        {o.order_code}
                        <div className="text-[10px] font-normal text-zinc-500">{o.created_at}</div>
                      </td>
                      <td className="px-4 py-3">
                        <div className="font-semibold text-white">{o.event_title}</div>
                        <div className="text-[11px] text-zinc-400">{o.venue_name}</div>
                        {o.addons_summary && (
                          <div className="text-[11px] text-[#FF2E54] mt-0.5">+ Extras: {o.addons_summary}</div>
                        )}
                      </td>
                      <td className="px-4 py-3 text-zinc-200">{o.seat_count}</td>
                      <td className="px-4 py-3">
                        {o.promo_code ? (
                          <span className="font-mono text-[11px] px-2 py-0.5 rounded bg-emerald-950/60 text-emerald-300 border border-emerald-800/70">
                            {o.promo_code} (-{formatUZS(o.discount_amount)})
                          </span>
                        ) : (
                          <span className="text-zinc-600">—</span>
                        )}
                      </td>
                      <td className="px-4 py-3 font-bold text-white">{formatUZS(o.total_amount)}</td>
                      <td className="px-4 py-3">
                        <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-zinc-800 text-zinc-300 uppercase">
                          {o.order_status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ))}

      {/* TAB 4: LOYALTY CLUB (Bronze -> Silver -> Gold + Ledger) */}
      {sectionTab === 'loyalty' && loyalty && (
        <div className="grid grid-cols-1 lg:grid-cols-[1fr_1.4fr] gap-5">
          <div className="bg-[#121216] rounded-lg border border-zinc-800 p-6 flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between mb-4">
                <span className="inline-flex items-center gap-2 font-display font-bold text-lg text-white">
                  <Award className="w-5 h-5 text-amber-400" />
                  STAGEPASS {loyalty.tier}
                </span>
                <span className="font-mono text-xs font-bold px-2.5 py-1 rounded bg-amber-950/60 text-amber-300 border border-amber-800/70">
                  {loyalty.discount_pct}% Cashback
                </span>
              </div>
              <div className="font-display font-extrabold text-4xl text-white tabular-nums">
                {loyalty.points.toLocaleString()} <span className="text-base font-medium text-zinc-400">pts</span>
              </div>
              <p className="text-xs text-zinc-400 mt-1.5">
                Redeemable right now at checkout: <strong className="text-emerald-400">{formatUZS(loyalty.redeemable_uzs)}</strong> (100 pts = 10,000 UZS)
              </p>

              <div className="mt-6">
                <div className="flex justify-between text-xs text-zinc-400 mb-1.5 tabular-nums">
                  <span>{loyalty.tier}</span>
                  <span>
                    {loyalty.next_tier ? `${loyalty.points_to_next} pts to ${loyalty.next_tier}` : 'Top Tier Reached'}
                  </span>
                </div>
                <div className="h-2 rounded-full bg-zinc-800 overflow-hidden">
                  <div
                    className="h-full bg-amber-400"
                    style={{
                      width: `${Math.min(100, Math.round((loyalty.points / (loyalty.tier === 'BRONZE' ? 500 : 1500)) * 100))}%`,
                    }}
                  />
                </div>
              </div>
            </div>

            <div className="mt-6 pt-4 border-t border-zinc-800 grid grid-cols-3 gap-2 text-center text-[11px]">
              {[
                { name: 'BRONZE', req: '0+ pts', perk: 'Earn 1 pt / 2k' },
                { name: 'SILVER', req: '500+ pts', perk: '3% Cashback' },
                { name: 'GOLD', req: '1,500+ pts', perk: '5% + Fast-Track' },
              ].map((tr) => (
                <div
                  key={tr.name}
                  className={`p-2 rounded border ${
                    loyalty.tier === tr.name ? 'bg-zinc-900 border-amber-500/60 text-white' : 'border-zinc-800/80 text-zinc-500'
                  }`}
                >
                  <div className="font-bold">{tr.name}</div>
                  <div className="mt-0.5">{tr.req}</div>
                  <div className="text-[10px] text-amber-400/90 mt-0.5">{tr.perk}</div>
                </div>
              ))}
            </div>
          </div>

          <div className="bg-[#121216] rounded-lg border border-zinc-800 overflow-hidden">
            <div className="px-5 py-3.5 border-b border-zinc-800 font-display font-bold text-sm text-white">
              {t('pointsLedger')}
            </div>
            <div className="divide-y divide-zinc-800/80 max-h-80 overflow-y-auto">
              {loyalty.history.map((h) => (
                <div key={h.entry_id} className="px-5 py-3 flex items-center justify-between gap-3 text-xs">
                  <div>
                    <div className="text-zinc-200 font-medium">{h.reason}</div>
                    <div className="text-[11px] text-zinc-500 font-mono">{h.created_at}</div>
                  </div>
                  <span
                    className={`font-mono font-bold tabular-nums shrink-0 ${
                      h.points_delta >= 0 ? 'text-emerald-400' : 'text-[#FF2E54]'
                    }`}
                  >
                    {h.points_delta >= 0 ? `+${h.points_delta}` : h.points_delta} pts
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* 3D Interactive Holographic Boarding Pass + Print Modal */}
      {printPass && (
        <div
          onClick={() => setPrintPass(null)}
          className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            onMouseMove={(e) => {
              const r = e.currentTarget.getBoundingClientRect();
              const px = (e.clientX - r.left) / r.width;
              const py = (e.clientY - r.top) / r.height;
              setHoloTilt({
                rx: (0.5 - py) * 14,
                ry: (px - 0.5) * 16,
                gx: Math.round(px * 100),
                gy: Math.round(py * 100),
              });
            }}
            onMouseLeave={() => setHoloTilt({ rx: 0, ry: 0, gx: 50, gy: 50 })}
            style={{
              transform: `perspective(1000px) rotateX(${holoTilt.rx}deg) rotateY(${holoTilt.ry}deg)`,
              transition: 'transform 120ms ease-out',
            }}
            className="max-w-md w-full"
          >
            <div
              id="printable-boarding-pass"
              className="relative bg-white text-zinc-950 rounded-xl border border-zinc-300 overflow-hidden shadow-2xl"
            >
              {/* Subtle Holographic Sheen Layer (hidden on print) */}
              <div
                className="no-print pointer-events-none absolute inset-0 opacity-25"
                style={{
                  background: `radial-gradient(circle at ${holoTilt.gx}% ${holoTilt.gy}%, rgba(255,46,84,0.35), rgba(168,85,247,0.18) 38%, transparent 70%)`,
                }}
              />
              <div className="bg-zinc-950 text-white p-5 flex items-center justify-between relative">
                <div className="flex items-center gap-2">
                  <Ticket className="w-4 h-4 text-[#FF2E54]" />
                  <span className="font-display font-extrabold tracking-tight">STAGEPASS 3D E-TICKET</span>
                </div>
                <button onClick={() => setPrintPass(null)} className="no-print text-zinc-400 hover:text-white" aria-label="Close">
                  <X className="w-5 h-5" />
                </button>
              </div>
              <div className="p-6 relative">
                <div className="text-xs font-mono font-bold text-[#FF2E54] mb-1">
                  {printPass.ticket_code} / ORDER {printPass.order_code}
                </div>
                <h3 className="font-display font-extrabold text-xl text-zinc-950 leading-snug">{printPass.event_title}</h3>
                <p className="text-xs text-zinc-500 mt-1">
                  {printPass.venue_name}, {printPass.venue_address}
                </p>

                <div className="grid grid-cols-2 gap-3 my-5 p-4 rounded-lg bg-zinc-100 border border-zinc-200 text-xs">
                  <div>
                    <div className="text-[10px] uppercase font-bold text-zinc-500">Date</div>
                    <div className="font-bold text-zinc-950 mt-0.5">{parseEventDateBadge(printPass.event_date).formatted}</div>
                  </div>
                  <div>
                    <div className="text-[10px] uppercase font-bold text-zinc-500">Holder</div>
                    <div className="font-bold text-zinc-950 mt-0.5">{printPass.holder_name}</div>
                  </div>
                  <div>
                    <div className="text-[10px] uppercase font-bold text-zinc-500">Section</div>
                    <div className="font-bold text-zinc-950 mt-0.5">{printPass.section_name}</div>
                  </div>
                  <div>
                    <div className="text-[10px] uppercase font-bold text-zinc-500">Seat</div>
                    <div className="font-bold text-zinc-950 mt-0.5">
                      Row {printPass.row_label}, Seat #{printPass.seat_number}
                    </div>
                  </div>
                </div>

                <div className="flex flex-col items-center py-2">
                  <div className="p-3 rounded-lg border border-zinc-200 bg-white">
                    <QrCodeSvg value={printPass.ticket_code} size={148} />
                  </div>
                  <p className="text-[11px] font-mono text-zinc-500 mt-2">
                    Move cursor to inspect 3D security sheen · Valid for 1 entry
                  </p>
                </div>

                <div className="no-print mt-5 flex gap-2">
                  <button
                    onClick={() => window.print()}
                    className="flex-1 py-2.5 rounded-md bg-zinc-950 hover:bg-zinc-800 text-white text-sm font-semibold inline-flex items-center justify-center gap-2"
                  >
                    <Printer className="w-4 h-4" />
                    Print / Save PDF
                  </button>
                  <button
                    onClick={() => setPrintPass(null)}
                    className="px-4 py-2.5 rounded-md border border-zinc-300 text-sm font-semibold text-zinc-700"
                  >
                    Close
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* 1-Click Seat Upgrade Modal (Balcony/Lower -> VIP, Pay Only Difference!) */}
      {upgradePass && (
        <div
          onClick={() => setUpgradePass(null)}
          className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="bg-[#121216] rounded-xl border border-zinc-800 max-w-lg w-full p-6 shadow-2xl max-h-[85vh] flex flex-col"
          >
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-2">
                <ArrowUpCircle className="w-5 h-5 text-amber-400" />
                <h3 className="font-display font-bold text-lg text-white">Upgrade Your Seat</h3>
              </div>
              <button onClick={() => setUpgradePass(null)} className="text-zinc-500 hover:text-white" aria-label="Close">
                <X className="w-5 h-5" />
              </button>
            </div>
            <p className="text-xs text-zinc-400 mb-4">
              Current seat: <strong className="text-white">{upgradePass.section_name} · Row {upgradePass.row_label} #{upgradePass.seat_number}</strong>{' '}
              ({formatUZS(upgradePass.price_paid)}). Pick a higher-tier seat below — you pay ONLY the difference.
            </p>

            {upgradeError && (
              <div className="mb-3 p-3 rounded bg-rose-950/60 border border-rose-800 text-xs text-rose-200 flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0 text-[#FF2E54]" />
                <span>{upgradeError}</span>
              </div>
            )}

            <div className="flex-1 overflow-y-auto space-y-2 pr-1">
              {upgradeLoading ? (
                <div className="py-10 text-center text-xs text-zinc-500">Loading available VIP seats...</div>
              ) : upgradeSeats.length === 0 ? (
                <div className="py-10 text-center text-xs text-zinc-500">No higher-tier seats left for this show.</div>
              ) : (
                upgradeSeats.slice(0, 16).map((s) => {
                  const diff = s.seat_price - upgradePass.price_paid;
                  return (
                    <div
                      key={s.seat_id}
                      className="px-3.5 py-2.5 rounded bg-zinc-900 border border-zinc-800 flex items-center justify-between gap-3 text-xs"
                    >
                      <div className="flex items-center gap-2.5 min-w-0">
                        <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ backgroundColor: s.color_hex }} />
                        <div className="min-w-0">
                          <div className="font-semibold text-white truncate">
                            {s.section_name} — Row {s.row_label}, Seat #{s.seat_number}
                          </div>
                          <div className="text-[11px] text-zinc-500">Full price {formatUZS(s.seat_price)}</div>
                        </div>
                      </div>
                      <button
                        disabled={upgradeBusySeat !== null}
                        onClick={() => handleConfirmUpgrade(s)}
                        className="px-3.5 py-1.5 rounded bg-amber-400 hover:bg-amber-300 text-zinc-950 font-bold text-xs shrink-0 tabular-nums"
                      >
                        {upgradeBusySeat === s.seat_id ? 'Upgrading...' : `Pay +${formatUZS(diff)}`}
                      </button>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>
      )}

      {/* List for Verified Resale Modal (Anti-Scalper 120% Cap Trigger!) */}
      {resalePass && (
        <div
          onClick={() => setResalePass(null)}
          className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="bg-[#121216] rounded-xl border border-zinc-800 max-w-md w-full p-6 shadow-2xl"
          >
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2">
                <Repeat className="w-5 h-5 text-purple-400" />
                <h3 className="font-display font-bold text-lg text-white">List on Resale Market</h3>
              </div>
              <button onClick={() => setResalePass(null)} className="text-zinc-500 hover:text-white" aria-label="Close">
                <X className="w-5 h-5" />
              </button>
            </div>
            <p className="text-xs text-zinc-400 leading-relaxed mb-4">
              List <strong className="text-white">{resalePass.ticket_code}</strong> ({resalePass.section_name} Row{' '}
              {resalePass.row_label} #{resalePass.seat_number}). Anti-scalper protection caps resale at{' '}
              <strong className="text-purple-300">
                {formatUZS(Math.round(resalePass.price_paid * 1.2))} (120% of {formatUZS(resalePass.price_paid)})
              </strong>. You receive 95% payout instantly when sold.
            </p>
            {resaleError && (
              <div className="mb-3 p-3 rounded bg-rose-950/60 border border-rose-800 text-xs text-rose-200 flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-[#FF2E54]" />
                <span>{resaleError}</span>
              </div>
            )}
            <form onSubmit={handleListResale} className="space-y-3">
              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="text-xs text-zinc-400">Asking Price (UZS)</label>
                  <span className="text-[11px] font-mono text-zinc-500">
                    Cap: {formatUZS(Math.round(resalePass.price_paid * 1.2))}
                  </span>
                </div>
                <div className="grid grid-cols-4 gap-1.5 mb-2">
                  {[
                    { label: 'Face', factor: 1.0 },
                    { label: '+10%', factor: 1.1 },
                    { label: '+20% Cap', factor: 1.2 },
                    { label: '+50% Test', factor: 1.5 },
                  ].map((opt) => {
                    const val = Math.round((resalePass.price_paid * opt.factor) / 1000) * 1000;
                    return (
                      <button
                        key={opt.label}
                        type="button"
                        onClick={() => {
                          setResalePriceInput(String(val));
                          setResaleError(null);
                        }}
                        className={`py-1.5 rounded border text-[11px] font-semibold transition-colors ${
                          opt.factor > 1.2
                            ? 'bg-rose-950/40 border-rose-800/60 text-rose-300 hover:bg-rose-950/70'
                            : 'bg-zinc-900 border-zinc-800 text-zinc-300 hover:border-purple-500'
                        }`}
                      >
                        {opt.label}
                      </button>
                    );
                  })}
                </div>
                <input
                  type="number"
                  required
                  min={10000}
                  step={1000}
                  value={resalePriceInput}
                  onChange={(e) => {
                    setResalePriceInput(e.target.value);
                    setResaleError(null);
                  }}
                  className="w-full h-10 px-3 rounded-md bg-zinc-900 border border-zinc-800 text-sm text-white tabular-nums focus:border-purple-500 focus:outline-none"
                />
                {Number(resalePriceInput) > 0 && (
                  <div className="mt-2 p-2.5 rounded bg-zinc-950 border border-zinc-800 flex items-center justify-between text-xs tabular-nums">
                    <span className="text-zinc-400">Your instant payout (95%)</span>
                    <span
                      className={`font-bold ${
                        Number(resalePriceInput) > Math.round(resalePass.price_paid * 1.2)
                          ? 'text-[#FF2E54]'
                          : 'text-emerald-400'
                      }`}
                    >
                      {Number(resalePriceInput) > Math.round(resalePass.price_paid * 1.2)
                        ? 'Exceeds 120% cap (DB trigger will block)'
                        : formatUZS(Math.round((Number(resalePriceInput) * 0.95) / 1000) * 1000)}
                    </span>
                  </div>
                )}
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setResalePass(null)}
                  className="px-4 py-2 rounded-md border border-zinc-800 text-xs font-semibold text-zinc-300 hover:bg-zinc-800"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={resaleBusy}
                  className="px-5 py-2 rounded-md bg-purple-600 hover:bg-purple-500 text-white text-xs font-semibold disabled:opacity-50"
                >
                  {resaleBusy ? 'Listing...' : 'List Ticket'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Confirm Refund Modal */}
      {confirmRefundPass && (
        <div
          onClick={() => setConfirmRefundPass(null)}
          className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="bg-[#121216] rounded-xl border border-zinc-800 max-w-md w-full p-6 shadow-2xl"
          >
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-display font-bold text-lg text-white">Refund this pass?</h3>
              <button onClick={() => setConfirmRefundPass(null)} className="text-zinc-500 hover:text-white" aria-label="Close">
                <X className="w-5 h-5" />
              </button>
            </div>
            <p className="text-xs text-zinc-400 leading-relaxed mb-5">
              Refunding <strong className="text-white">{confirmRefundPass.ticket_code}</strong> releases the seat back to the box office,
              triggers automatic waitlist alerts, and returns{' '}
              <strong className="text-emerald-400">{formatUZS(confirmRefundPass.price_paid)}</strong> to your wallet.
            </p>
            <div className="flex justify-end gap-2">
              <button
                onClick={() => setConfirmRefundPass(null)}
                className="px-4 py-2 rounded-md border border-zinc-800 text-xs font-semibold text-zinc-300 hover:bg-zinc-800"
              >
                Keep Pass
              </button>
              <button
                onClick={() => handleRefund(confirmRefundPass)}
                className="px-5 py-2 rounded-md bg-[#FF2E54] hover:bg-[#E11D48] text-white text-xs font-semibold"
              >
                Refund {formatUZS(confirmRefundPass.price_paid)}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Transfer Ticket Modal */}
      {transferPass && (
        <div
          onClick={() => setTransferPass(null)}
          className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="bg-[#121216] rounded-xl border border-zinc-800 max-w-md w-full p-6 shadow-2xl"
          >
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-display font-bold text-lg text-white">Transfer Pass</h3>
              <button onClick={() => setTransferPass(null)} className="text-zinc-500 hover:text-white" aria-label="Close">
                <X className="w-5 h-5" />
              </button>
            </div>
            <p className="text-xs text-zinc-400 mb-4">
              Send <strong className="text-white">{transferPass.ticket_code}</strong> ({transferPass.section_name}, Row {transferPass.row_label}{' '}
              #{transferPass.seat_number}) to another STAGEPASS account.
            </p>
            {transferError && (
              <div className="mb-3 p-3 rounded-md bg-rose-950/60 border border-rose-800 text-xs text-rose-200 flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0 text-[#FF2E54]" />
                <span>{transferError}</span>
              </div>
            )}
            <form onSubmit={handleTransfer} className="space-y-3">
              {friendsDir.length > 0 && (
                <div>
                  <div className="text-[11px] text-zinc-500 mb-1.5">Quick select STAGEPASS friend</div>
                  <div className="flex flex-wrap gap-1.5">
                    {friendsDir.map((f) => (
                      <button
                        key={f.username}
                        type="button"
                        onClick={() => {
                          setRecipientInput(f.username);
                          setTransferError(null);
                        }}
                        className={`px-2.5 py-1 rounded border text-xs font-medium transition-colors ${
                          recipientInput.toLowerCase() === f.username.toLowerCase()
                            ? 'bg-[#FF2E54]/20 border-[#FF2E54] text-white'
                            : 'bg-zinc-900 border-zinc-800 text-zinc-300 hover:border-zinc-600'
                        }`}
                      >
                        {f.full_name.split(' ')[0]} <span className="text-zinc-500">@{f.username}</span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
              <div>
                <label className="block text-xs text-zinc-400 mb-1">Recipient username or email</label>
                <input
                  type="text"
                  required
                  value={recipientInput}
                  onChange={(e) => {
                    setRecipientInput(e.target.value);
                    setTransferError(null);
                  }}
                  placeholder="malika or jasur.b@gmail.com"
                  className="w-full h-10 px-3 rounded-md bg-zinc-900 border border-zinc-800 text-sm text-white placeholder:text-zinc-600 focus:border-zinc-500 focus:outline-none"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setTransferPass(null)}
                  className="px-4 py-2 rounded-md border border-zinc-800 text-xs font-semibold text-zinc-300 hover:bg-zinc-800"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={transferring}
                  className="px-5 py-2 rounded-md bg-[#FF2E54] hover:bg-[#E11D48] text-white text-xs font-semibold disabled:opacity-50"
                >
                  {transferring ? 'Transferring...' : 'Transfer Pass'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </main>
  );
};
