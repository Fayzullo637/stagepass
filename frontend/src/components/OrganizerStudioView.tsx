import React, { useEffect, useRef, useState } from 'react';
import jsQR from 'jsqr';
import {
  Plus,
  Edit3,
  Trash2,
  Ban,
  CheckCircle2,
  ShieldAlert,
  Lock,
  TrendingUp,
  Ticket,
  Users,
  RotateCcw,
  Tag,
  X,
  QrCode,
  Download,
  Search,
  Camera,
  CameraOff,
  Flame,
  Zap,
  Smartphone,
  Copy,
  Check,
  Volume2,
  Shield,
  Pause,
  Play,
} from 'lucide-react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell } from 'recharts';
import type { Category, EventCatalogItem, User, Venue } from '../types';
import { apiFetch, formatUZS, getStoredToken } from '../api';
import { QrCodeSvg } from './QrCodeSvg';
import { AdminUsersPanel } from './AdminUsersPanel';
import { useI18n } from '../i18n';

interface OrganizerStudioViewProps {
  user: User | null;
  venues: Venue[];
  categories: Category[];
  onRequireAuth: () => void;
  onEventsChanged: () => Promise<void>;
}

const POSTER_CHOICES = [
  { label: 'Symphony Concert Hall', url: '/posters/poster_symphony.jpg' },
  { label: 'Classical Ballet Stage', url: '/posters/poster_ballet.jpg' },
  { label: 'Night Football Stadium', url: '/posters/poster_football.jpg' },
  { label: 'Live Jazz Saxophone', url: '/posters/poster_jazz.jpg' },
  { label: 'Arena Concert Lights', url: '/posters/poster_electronic.jpg' },
  { label: 'Stand-Up Spotlight Stage', url: '/posters/poster_standup.jpg' },
];

function shortEventLabel(title: string): string {
  const clean = title.split('—')[0].split(':')[0].trim();
  const mapped = clean
    .replace('Electronic Orchestra', 'Electro Orch')
    .replace('Magic City Golden Hour Jazz Night', 'Jazz Night')
    .replace('Hans Zimmer Tribute', 'Hans Zimmer')
    .replace('New Year Eve Symphony Gala', 'NYE Symphony')
    .replace('Tashkent Late-Night Stand-Up Special', 'Stand-Up')
    .replace('Tashkent Football Derby', 'Football Derby');
  return mapped.length > 15 ? `${mapped.slice(0, 14)}…` : mapped;
}

export const OrganizerStudioView: React.FC<OrganizerStudioViewProps> = ({
  user,
  venues,
  categories,
  onRequireAuth,
  onEventsChanged,
}) => {
  const { t } = useI18n();
  const [overview, setOverview] = useState<any>(null);
  const [allEvents, setAllEvents] = useState<EventCatalogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [studioTab, setStudioTab] = useState<'analytics' | 'heatmap' | 'events' | 'gate' | 'users'>('analytics');
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const [scanCode, setScanCode] = useState('');
  const [verifiedTicket, setVerifiedTicket] = useState<any>(null);
  const [scanError, setScanError] = useState<string | null>(null);
  const [turnstileStatus, setTurnstileStatus] = useState<'IDLE' | 'GRANTED' | 'DENIED'>('IDLE');
  const [autoCheckin, setAutoCheckin] = useState(true);
  const [cameraOn, setCameraOn] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const rafRef = useRef<number | null>(null);
  const lastScannedRef = useRef<{ code: string; at: number }>({ code: '', at: 0 });

  // Seat Heatmap & Dynamic Surge Pricing
  const [heatmapEventId, setHeatmapEventId] = useState<number>(1);
  const [heatmapData, setHeatmapData] = useState<any>(null);
  const [heatmapBusy, setHeatmapBusy] = useState(false);
  const [customBasePrice, setCustomBasePrice] = useState('');
  const [scanHistory, setScanHistory] = useState<
    Array<{ at: string; code: string; holder: string; ok: boolean; reason: string }>
  >([]);

  // Multi-Device Wi-Fi LAN Info
  const [lanInfo, setLanInfo] = useState<{ lan_ip: string; lan_url: string; event1_url: string } | null>(null);
  const [copiedLan, setCopiedLan] = useState(false);

  const [modalOpen, setModalOpen] = useState(false);
  const [editingEvent, setEditingEvent] = useState<EventCatalogItem | null>(null);
  const [confirmAction, setConfirmAction] = useState<{ kind: 'cancel' | 'delete'; event: EventCatalogItem } | null>(null);
  const [actionBusy, setActionBusy] = useState(false);

  const [form, setForm] = useState({
    title: '',
    artist: '',
    description: '',
    venue_id: 1,
    category_id: 1,
    event_date: '2027-02-18 19:30',
    doors_open: '18:30',
    base_price: 160000,
    poster_url: '/posters/poster_electronic.jpg',
  });

  const [promoForm, setPromoForm] = useState({ code: '', discount_pct: 15, max_uses: 40, expires_at: '2027-08-01' });

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setModalOpen(false);
        setConfirmAction(null);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const isAllowed = user && (user.role === 'ADMIN' || user.role === 'ORGANIZER');

  const loadStudio = async () => {
    if (!isAllowed) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const [ov, evs] = await Promise.all([
        apiFetch('/api/studio/overview'),
        apiFetch<EventCatalogItem[]>('/api/events?include_cancelled=true'),
      ]);
      setOverview(ov);
      setAllEvents(evs);
    } catch (err: any) {
      setFeedback({ type: 'err', text: err.message });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadStudio();
    if (isAllowed && !lanInfo) {
      apiFetch<{ lan_ip: string; lan_url: string; event1_url: string }>('/api/network/info')
        .then(setLanInfo)
        .catch(() => {});
    }
  }, [user?.user_id, user?.role]);

  const loadHeatmap = async (eid: number) => {
    if (!isAllowed) return;
    try {
      const hm = await apiFetch(`/api/studio/events/${eid}/heatmap`);
      setHeatmapData(hm);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    if (studioTab === 'heatmap' && isAllowed) {
      loadHeatmap(heatmapEventId);
    }
  }, [studioTab, heatmapEventId, user?.user_id]);

  // Turnstile audio chime (Web Audio API — zero external assets!)
  const playTurnstileTone = (ok: boolean) => {
    try {
      const AC = window.AudioContext || (window as any).webkitAudioContext;
      if (!AC) return;
      const ctx = new AC();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = ok ? 'sine' : 'sawtooth';
      osc.frequency.setValueAtTime(ok ? 880 : 210, ctx.currentTime);
      if (ok) osc.frequency.setValueAtTime(1174, ctx.currentTime + 0.08);
      gain.gain.setValueAtTime(0.12, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + (ok ? 0.22 : 0.35));
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + (ok ? 0.24 : 0.36));
    } catch {
      // ignore audio restrictions
    }
  };

  const stopCamera = () => {
    if (rafRef.current) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((tr) => tr.stop());
      streamRef.current = null;
    }
    setCameraOn(false);
  };

  useEffect(() => {
    return () => stopCamera();
  }, []);

  useEffect(() => {
    if (studioTab !== 'gate' && cameraOn) stopCamera();
  }, [studioTab]);

  if (!isAllowed) {
    return (
      <main className="max-w-xl mx-auto px-4 py-20">
        <div className="bg-[#121216] rounded-lg border border-zinc-800 p-8 text-center">
          <div className="w-11 h-11 rounded-md bg-zinc-900 border border-zinc-800 text-amber-400 flex items-center justify-center mx-auto mb-4">
            <Lock className="w-5 h-5" />
          </div>
          <h1 className="font-display font-bold text-2xl text-white">
            Organizer Access Required
          </h1>
          <p className="text-sm text-zinc-400 mt-2 leading-relaxed">
            Signed in as <strong className="text-zinc-200">{user?.full_name || 'Guest'}</strong> (
            <code className="font-mono text-xs text-zinc-300">{user?.role || 'GUEST'}</code>). Box-office revenue,
            event publishing, and gate check-in require an Organizer or Admin account.
          </p>
          <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
            {!user && (
              <button
                onClick={onRequireAuth}
                className="px-5 py-2.5 rounded-md bg-[#FF2E54] hover:bg-[#E11D48] text-white text-sm font-semibold"
              >
                Sign In with Staff Account
              </button>
            )}
          </div>
        </div>
      </main>
    );
  }

  const openCreateModal = () => {
    setEditingEvent(null);
    setForm({
      title: '',
      artist: '',
      description: '',
      venue_id: venues[0]?.venue_id || 1,
      category_id: categories[0]?.category_id || 1,
      event_date: '2027-02-20 19:30',
      doors_open: '18:30',
      base_price: 165000,
      poster_url: '/posters/poster_electronic.jpg',
    });
    setModalOpen(true);
  };

  const openEditModal = (ev: EventCatalogItem) => {
    setEditingEvent(ev);
    setForm({
      title: ev.title,
      artist: ev.artist,
      description: ev.description,
      venue_id: ev.venue_id,
      category_id: ev.category_id,
      event_date: ev.event_date,
      doors_open: ev.doors_open,
      base_price: ev.base_price,
      poster_url: ev.poster_url,
    });
    setModalOpen(true);
  };

  const handleSaveEvent = async (e: React.FormEvent) => {
    e.preventDefault();
    setFeedback(null);
    try {
      if (editingEvent) {
        await apiFetch(`/api/events/${editingEvent.event_id}`, {
          method: 'PUT',
          body: JSON.stringify({
            title: form.title,
            artist: form.artist,
            description: form.description,
            event_date: form.event_date,
            base_price: Number(form.base_price),
          }),
        });
        setFeedback({ type: 'ok', text: `Updated "${form.title}".` });
      } else {
        await apiFetch('/api/events', {
          method: 'POST',
          body: JSON.stringify({ ...form, base_price: Number(form.base_price) }),
        });
        setFeedback({ type: 'ok', text: `Published "${form.title}".` });
      }
      setModalOpen(false);
      await Promise.all([loadStudio(), onEventsChanged()]);
    } catch (err: any) {
      setFeedback({ type: 'err', text: err.message });
    }
  };

  const handleCancelBulkRefund = async (ev: EventCatalogItem) => {
    setActionBusy(true);
    setFeedback(null);
    try {
      const res = await apiFetch<any>(`/api/events/${ev.event_id}/cancel-refund`, {
        method: 'POST',
        body: JSON.stringify({ simulate_failure: false }),
      });
      setConfirmAction(null);
      setFeedback({
        type: 'ok',
        text: `Event ${res.event_code} cancelled — ${formatUZS(res.refunded_uzs)} refunded across ${res.affected_tickets} passes.`,
      });
      await Promise.all([loadStudio(), onEventsChanged()]);
    } catch (err: any) {
      setFeedback({ type: 'err', text: err.message });
    } finally {
      setActionBusy(false);
    }
  };

  const handleDeleteEvent = async (ev: EventCatalogItem) => {
    setActionBusy(true);
    setFeedback(null);
    try {
      await apiFetch(`/api/events/${ev.event_id}`, { method: 'DELETE' });
      setConfirmAction(null);
      setFeedback({ type: 'ok', text: `Deleted event ${ev.event_code}.` });
      await Promise.all([loadStudio(), onEventsChanged()]);
    } catch (err: any) {
      setFeedback({ type: 'err', text: err.message });
    } finally {
      setActionBusy(false);
    }
  };

  const handleDownloadCsv = async (ev: EventCatalogItem) => {
    const token = getStoredToken();
    const resp = await fetch(`/api/events/${ev.event_id}/manifest.csv`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!resp.ok) return;
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${ev.event_code}_attendees.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const runVerifyAndTurnstile = async (rawCode: string) => {
    const code = rawCode.trim().split('|')[0].trim().toUpperCase();
    if (!code) return;
    const nowStr = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    setScanCode(code);
    setScanError(null);
    setVerifiedTicket(null);
    setTurnstileStatus('IDLE');
    try {
      const res = await apiFetch<any>(`/api/tickets/verify/${encodeURIComponent(code)}`);
      if (res.ticket_status === 'VALID') {
        if (autoCheckin) {
          await apiFetch(`/api/tickets/${res.ticket_id}/checkin`, { method: 'POST' });
          setVerifiedTicket({ ...res, ticket_status: 'USED', just_checked_in: true });
          setTurnstileStatus('GRANTED');
          playTurnstileTone(true);
          setScanHistory((prev) => [{ at: nowStr, code: res.ticket_code, holder: res.holder_name, ok: true, reason: 'Checked in' }, ...prev.slice(0, 7)]);
          setFeedback({ type: 'ok', text: `TURNSTILE OPEN: ${res.holder_name} (${res.ticket_code}) checked in.` });
          await loadStudio();
        } else {
          setVerifiedTicket(res);
          setTurnstileStatus('GRANTED');
          playTurnstileTone(true);
          setScanHistory((prev) => [{ at: nowStr, code: res.ticket_code, holder: res.holder_name, ok: true, reason: 'Verified' }, ...prev.slice(0, 7)]);
        }
      } else {
        setVerifiedTicket(res);
        setTurnstileStatus('DENIED');
        playTurnstileTone(false);
        setScanHistory((prev) => [{ at: nowStr, code: res.ticket_code, holder: res.holder_name, ok: false, reason: res.ticket_status }, ...prev.slice(0, 7)]);
        setScanError(`ACCESS DENIED: Ticket ${res.ticket_code} is ${res.ticket_status} (cannot re-enter).`);
      }
    } catch (err: any) {
      setTurnstileStatus('DENIED');
      playTurnstileTone(false);
      setScanHistory((prev) => [{ at: nowStr, code, holder: 'Unknown', ok: false, reason: 'Not found' }, ...prev.slice(0, 7)]);
      setScanError(err.message);
    }
  };

  const handleVerifyCode = async (e: React.FormEvent) => {
    e.preventDefault();
    await runVerifyAndTurnstile(scanCode);
  };

  const startCameraScanner = async () => {
    setCameraError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'environment' },
        audio: false,
      });
      streamRef.current = stream;
      setCameraOn(true);
      setTimeout(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          videoRef.current.play().catch(() => {});
          const scanLoop = () => {
            const video = videoRef.current;
            const canvas = canvasRef.current;
            if (!video || !canvas || !streamRef.current) return;
            if (video.readyState === video.HAVE_ENOUGH_DATA) {
              canvas.width = video.videoWidth;
              canvas.height = video.videoHeight;
              const ctx = canvas.getContext('2d', { willReadFrequently: true });
              if (ctx) {
                ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
                const imgData = ctx.getImageData(0, 0, canvas.width, canvas.height);
                const decoded = jsQR(imgData.data, imgData.width, imgData.height);
                if (decoded?.data) {
                  const candidate = decoded.data.trim().toUpperCase();
                  const now = Date.now();
                  if (candidate !== lastScannedRef.current.code || now - lastScannedRef.current.at > 3500) {
                    lastScannedRef.current = { code: candidate, at: now };
                    runVerifyAndTurnstile(candidate);
                  }
                }
              }
            }
            rafRef.current = requestAnimationFrame(scanLoop);
          };
          rafRef.current = requestAnimationFrame(scanLoop);
        }
      }, 100);
    } catch (err: any) {
      setCameraError(err?.message || 'Camera permission denied or no webcam detected. Use manual input or Quick Demo Scan below.');
      setCameraOn(false);
    }
  };

  const handleApplyDynamicPricing = async (payload: {
    pct_change?: number;
    new_base_price?: number;
    flash_promo_code?: string;
    flash_discount_pct?: number;
  }) => {
    setHeatmapBusy(true);
    setFeedback(null);
    try {
      const res = await apiFetch<any>(`/api/studio/events/${heatmapEventId}/pricing`, {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      if (res.flash_promo) {
        setFeedback({
          type: 'ok',
          text: `Flash Promo ${res.flash_promo.code} (-${res.flash_promo.discount_pct}%) is now LIVE for all buyers!`,
        });
      } else {
        setFeedback({
          type: 'ok',
          text: `Dynamic pricing updated: ${formatUZS(res.old_base_price)} → ${formatUZS(res.new_base_price)} (broadcasted live via WebSocket).`,
        });
      }
      await Promise.all([loadHeatmap(heatmapEventId), loadStudio(), onEventsChanged()]);
    } catch (err: any) {
      setFeedback({ type: 'err', text: err.message });
    } finally {
      setHeatmapBusy(false);
    }
  };

  const handleCheckIn = async (ticketId: number) => {
    setFeedback(null);
    try {
      const res = await apiFetch<{ ticket_code: string }>(`/api/tickets/${ticketId}/checkin`, { method: 'POST' });
      setFeedback({ type: 'ok', text: `Gate entry confirmed for ${res.ticket_code}.` });
      if (verifiedTicket && verifiedTicket.ticket_id === ticketId) {
        setVerifiedTicket({ ...verifiedTicket, ticket_status: 'USED' });
      }
      await loadStudio();
    } catch (err: any) {
      setFeedback({ type: 'err', text: err.message });
    }
  };

  const handleCreatePromo = async (e: React.FormEvent) => {
    e.preventDefault();
    setFeedback(null);
    try {
      await apiFetch('/api/promos', {
        method: 'POST',
        body: JSON.stringify({
          code: promoForm.code.toUpperCase(),
          discount_pct: Number(promoForm.discount_pct),
          max_uses: Number(promoForm.max_uses),
          expires_at: promoForm.expires_at,
        }),
      });
      const created = promoForm.code.toUpperCase();
      setPromoForm({ code: '', discount_pct: 15, max_uses: 40, expires_at: '2027-08-01' });
      setFeedback({ type: 'ok', text: `Created promo code ${created}.` });
      await loadStudio();
    } catch (err: any) {
      setFeedback({ type: 'err', text: err.message });
    }
  };

  const handleTogglePromo = async (promo: any) => {
    setFeedback(null);
    const nextActive = promo.is_active ? 0 : 1;
    try {
      await apiFetch(`/api/promos/${promo.promo_id}`, {
        method: 'PATCH',
        body: JSON.stringify({ is_active: nextActive }),
      });
      setFeedback({
        type: 'ok',
        text: `Promo ${promo.code} ${nextActive ? 'activated' : 'paused'}.`,
      });
      await loadStudio();
    } catch (err: any) {
      setFeedback({ type: 'err', text: err.message });
    }
  };

  const handleBumpPromoLimit = async (promo: any) => {
    setFeedback(null);
    try {
      await apiFetch(`/api/promos/${promo.promo_id}`, {
        method: 'PATCH',
        body: JSON.stringify({ max_uses: promo.max_uses + 25 }),
      });
      setFeedback({
        type: 'ok',
        text: `Increased ${promo.code} limit to ${promo.max_uses + 25} uses.`,
      });
      await loadStudio();
    } catch (err: any) {
      setFeedback({ type: 'err', text: err.message });
    }
  };

  const handleDeletePromo = async (promo: any) => {
    setFeedback(null);
    try {
      await apiFetch(`/api/promos/${promo.promo_id}`, { method: 'DELETE' });
      setFeedback({ type: 'ok', text: `Deleted promo ${promo.code}.` });
      await loadStudio();
    } catch (err: any) {
      setFeedback({ type: 'err', text: err.message });
    }
  };

  if (loading && !overview) {
    return (
      <div className="max-w-[1360px] mx-auto px-4 sm:px-6 py-10">
        <div className="h-96 rounded-lg bg-zinc-900 animate-pulse" />
      </div>
    );
  }

  const kpis = overview?.kpis || {};
  const chartData = (overview?.events_revenue || []).slice(0, 8).map((r: any) => ({
    name: shortEventLabel(r.title),
    fullTitle: r.title,
    revenueM: Number((r.net_ticket_revenue / 1_000_000).toFixed(2)),
    occupancy: r.occupancy_pct,
  }));
  const monthlyData = (overview?.monthly_revenue || []).map((m: any) => ({
    month: m.month.slice(5),
    fullMonth: m.month,
    revenueM: Number((m.revenue / 1_000_000).toFixed(2)),
    orders: m.orders_count,
  }));

  return (
    <main className="max-w-[1360px] mx-auto px-4 sm:px-6 py-8 pb-20">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-8">
        <div>
          <h1 className="font-display font-extrabold text-3xl tracking-tight text-white">Organizer Studio</h1>
          <p className="text-sm text-zinc-400 mt-1">
            Box-office sales, live shows, and gate check-in ({user?.role})
          </p>
        </div>
        <button
          onClick={openCreateModal}
          className="inline-flex items-center gap-2 px-5 py-2.5 rounded-md bg-[#FF2E54] hover:bg-[#E11D48] text-white text-sm font-semibold self-start sm:self-auto"
        >
          <Plus className="w-4 h-4" />
          <span>Publish Event</span>
        </button>
      </div>

      {feedback && (
        <div
          className={`mb-6 p-3.5 rounded-md border text-sm flex items-center justify-between gap-3 ${
            feedback.type === 'ok'
              ? 'bg-emerald-950/50 border-emerald-800 text-emerald-200'
              : 'bg-rose-950/60 border-rose-800 text-rose-200'
          }`}
        >
          <div className="flex items-center gap-2">
            {feedback.type === 'ok' ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
            ) : (
              <ShieldAlert className="w-4 h-4 text-[#FF2E54] shrink-0" />
            )}
            <span>{feedback.text}</span>
          </div>
          <button onClick={() => setFeedback(null)} className="text-xs opacity-70 hover:opacity-100">
            Dismiss
          </button>
        </div>
      )}

      {/* 4 KPI Strip */}
      <section className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        {[
          { label: 'Net Revenue', value: formatUZS(kpis.total_revenue || 0), icon: TrendingUp, accent: 'text-emerald-400' },
          { label: 'Passes Sold', value: String(kpis.total_tickets_sold || 0), icon: Ticket, accent: 'text-[#FF2E54]' },
          { label: 'Avg Occupancy', value: `${kpis.avg_occupancy_pct || 0}%`, icon: Users, accent: 'text-sky-400' },
          { label: 'Refunded', value: String(kpis.total_refunded || 0), icon: RotateCcw, accent: 'text-amber-400' },
        ].map((card) => (
          <div key={card.label} className="bg-[#121216] rounded-lg border border-zinc-800 p-5">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs text-zinc-400">{card.label}</span>
              <card.icon className={`w-4 h-4 ${card.accent}`} />
            </div>
            <div className="font-display font-extrabold text-xl sm:text-2xl text-white tabular-nums">{card.value}</div>
          </div>
        ))}
      </section>

      {/* Underline Sub-Navigation */}
      <div className="flex flex-wrap gap-6 border-b border-zinc-800 mb-6">
        {[
          { id: 'analytics' as const, label: 'Revenue & Analytics', icon: TrendingUp },
          { id: 'heatmap' as const, label: t('heatmapPricing'), icon: Flame },
          { id: 'events' as const, label: `Managed Events (${allEvents.length})`, icon: Ticket },
          { id: 'gate' as const, label: t('turnstileGate'), icon: QrCode },
          ...(user?.role === 'ADMIN' ? [{ id: 'users' as const, label: 'Users & Roles', icon: Shield }] : []),
        ].map((tabItem) => (
          <button
            key={tabItem.id}
            onClick={() => setStudioTab(tabItem.id)}
            className={`pb-3 -mb-px inline-flex items-center gap-2 text-sm font-semibold border-b-2 transition-colors ${
              studioTab === tabItem.id
                ? 'border-white text-white'
                : 'border-transparent text-zinc-500 hover:text-zinc-200'
            }`}
          >
            <tabItem.icon className="w-4 h-4" />
            <span>{tabItem.label}</span>
          </button>
        ))}
      </div>

      {/* TAB 1: Revenue Analytics */}
      {studioTab === 'analytics' && (
        <section className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="lg:col-span-2 bg-[#121216] rounded-lg border border-zinc-800 p-5">
            <div className="mb-4">
              <h2 className="font-display font-bold text-base text-white">Revenue by Event</h2>
              <p className="text-xs text-zinc-500">Net box-office sales in millions UZS</p>
            </div>
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} margin={{ top: 18, right: 16, left: 0, bottom: 8 }}>
                  <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#A1A1AA' }} axisLine={false} tickLine={false} />
                  <YAxis
                    domain={[0, (dataMax: number) => Math.ceil((dataMax + 5) / 10) * 10]}
                    tick={{ fontSize: 11, fill: '#71717A' }}
                    axisLine={false}
                    tickLine={false}
                    unit="M"
                  />
                  <Tooltip
                    formatter={(v: any) => [`${v}M UZS`, 'Net Revenue']}
                    contentStyle={{
                      backgroundColor: '#18181D',
                      borderRadius: 6,
                      border: '1px solid #3F3F46',
                      fontSize: 12,
                      color: '#FAFAFA',
                    }}
                    itemStyle={{ color: '#FAFAFA' }}
                    cursor={{ fill: 'rgba(255,255,255,0.04)' }}
                  />
                  <Bar dataKey="revenueM" radius={[4, 4, 0, 0]} maxBarSize={48}>
                    {chartData.map((_: any, idx: number) => (
                      <Cell key={idx} fill={idx === 0 ? '#FF2E54' : '#3F3F46'} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="bg-[#121216] rounded-lg border border-zinc-800 p-5">
            <h2 className="font-display font-bold text-base text-white mb-1">Revenue by Tier</h2>
            <p className="text-xs text-zinc-500 mb-6">Across all 5 Tashkent venues</p>
            <div className="space-y-5">
              {(overview?.tier_revenue || []).map((t: any) => {
                const pct = Math.round((t.revenue / Math.max(kpis.total_revenue || 1, 1)) * 100);
                return (
                  <div key={t.tier}>
                    <div className="flex items-center justify-between text-xs mb-1.5">
                      <span className="font-medium text-zinc-200 flex items-center gap-1.5 truncate pr-2">
                        <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ backgroundColor: t.color_hex }} />
                        <span className="truncate">{t.tier}</span>
                      </span>
                      <span className="font-bold text-white tabular-nums shrink-0">{formatUZS(t.revenue)}</span>
                    </div>
                    <div className="h-2 rounded-full bg-zinc-800 overflow-hidden">
                      <div className="h-full rounded-full" style={{ width: `${Math.max(pct, 4)}%`, backgroundColor: t.color_hex }} />
                    </div>
                    <div className="text-[11px] text-zinc-500 mt-1 tabular-nums">
                      {t.tickets_sold} passes sold ({pct}%)
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {monthlyData.length > 0 && (
            <div className="lg:col-span-3 bg-[#121216] rounded-lg border border-zinc-800 p-5">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h2 className="font-display font-bold text-base text-white">12-Month Box-Office Revenue Trend</h2>
                  <p className="text-xs text-zinc-500">Confirmed monthly order volume across 2026 (millions UZS)</p>
                </div>
                <span className="text-xs font-mono text-zinc-400">{monthlyData.length} months tracked</span>
              </div>
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={monthlyData} margin={{ top: 10, right: 16, left: 0, bottom: 4 }}>
                    <XAxis dataKey="month" tick={{ fontSize: 11, fill: '#A1A1AA' }} axisLine={false} tickLine={false} />
                    <YAxis tick={{ fontSize: 11, fill: '#71717A' }} axisLine={false} tickLine={false} unit="M" />
                    <Tooltip
                      formatter={(v: any, _k: any, item: any) => [
                        `${v}M UZS (${item?.payload?.orders || 0} orders)`,
                        item?.payload?.fullMonth || 'Month',
                      ]}
                      contentStyle={{
                        backgroundColor: '#18181D',
                        borderRadius: 6,
                        border: '1px solid #3F3F46',
                        fontSize: 12,
                        color: '#FAFAFA',
                      }}
                      itemStyle={{ color: '#FAFAFA' }}
                      cursor={{ fill: 'rgba(255,255,255,0.04)' }}
                    />
                    <Bar dataKey="revenueM" fill="#10B981" radius={[4, 4, 0, 0]} maxBarSize={42} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}
        </section>
      )}

      {/* TAB 1B: Live Seat Heatmap & Dynamic Surge Pricing */}
      {studioTab === 'heatmap' && (
        <section className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="lg:col-span-2 bg-[#121216] rounded-lg border border-zinc-800 p-5">
            <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
              <div>
                <h2 className="font-display font-bold text-base text-white flex items-center gap-2">
                  <Flame className="w-4 h-4 text-[#FF2E54]" />
                  Live Venue Demand Heatmap
                </h2>
                <p className="text-xs text-zinc-400">
                  Color intensity reflects real-time row sell-through velocity from <code className="font-mono text-zinc-200">vw_seat_availability</code>.
                </p>
              </div>
              <select
                value={heatmapEventId}
                onChange={(e) => setHeatmapEventId(Number(e.target.value))}
                className="h-9 px-3 rounded-md bg-zinc-900 border border-zinc-800 text-xs font-medium text-white focus:border-zinc-500 focus:outline-none"
              >
                {allEvents.map((ev) => (
                  <option key={ev.event_id} value={ev.event_id}>
                    {ev.event_code} — {ev.title}
                  </option>
                ))}
              </select>
            </div>

            {heatmapData && (
              <>
                <div className="rounded-lg bg-[#09090B] border border-zinc-800/90 p-3 mb-4">
                  <svg
                    viewBox={`0 0 1000 ${heatmapData.event.venue_type === 'STADIUM' ? 512 : heatmapData.event.venue_type === 'THEATER' ? 460 : 450}`}
                    className="w-full h-auto max-h-[390px]"
                  >
                    {heatmapData.event.venue_type === 'STADIUM' ? (
                      <g>
                        <rect x="125" y="42" width="750" height="450" rx="54" fill="#121216" stroke="#27272A" strokeWidth="1.5" />
                        <rect x="265" y="160" width="470" height="210" rx="6" fill="#064E3B" fillOpacity="0.45" stroke="#34D399" strokeOpacity="0.4" />
                        <line x1="500" y1="160" x2="500" y2="370" stroke="#ECFDF5" strokeOpacity="0.35" />
                        <circle cx="500" cy="265" r="34" fill="none" stroke="#ECFDF5" strokeOpacity="0.35" />
                        <text x="500" y="269" textAnchor="middle" fill="#A7F3D0" fillOpacity="0.45" fontSize="13" fontWeight="700" letterSpacing="3">
                          MILLIY PITCH
                        </text>
                      </g>
                    ) : heatmapData.event.venue_type === 'THEATER' ? (
                      <g>
                        <path d="M 270 0 L 730 0 L 730 56 Q 500 80 270 56 Z" fill="#18181D" stroke="#3F3F46" />
                        <text x="500" y="40" textAnchor="middle" fill="#FAFAFA" fontSize="13" fontWeight="700" letterSpacing="2">
                          STAGE
                        </text>
                        <path d="M 340 80 Q 500 120 660 80 Q 500 98 340 80 Z" fill="#27201A" stroke="#78350F" />
                        <rect x="96" y="150" width="72" height="198" rx="8" fill="#141419" stroke="#27272A" />
                        <rect x="832" y="150" width="72" height="198" rx="8" fill="#141419" stroke="#27272A" />
                      </g>
                    ) : (
                      <g>
                        <path d="M 320 0 L 680 0 L 680 54 Q 500 88 320 54 Z" fill="#18181D" stroke="#3F3F46" />
                        <text x="500" y="42" textAnchor="middle" fill="#FAFAFA" fontSize="14" fontWeight="700" letterSpacing="2.5">
                          STAGE
                        </text>
                      </g>
                    )}
                    {(heatmapData.seats || []).map((s: any) => {
                      const heat = s.row_heat ?? 0;
                      const fill =
                        s.seat_status === 'AVAILABLE'
                          ? '#27272A'
                          : heat >= 0.8
                          ? '#FF2E54'
                          : heat >= 0.6
                          ? '#F59E0B'
                          : heat >= 0.35
                          ? '#10B981'
                          : '#38BDF8';
                      return (
                        <circle
                          key={s.seat_id}
                          cx={s.x_pos}
                          cy={s.y_pos}
                          r={s.seat_status === 'SOLD' ? 6.6 : 4.8}
                          fill={fill}
                          fillOpacity={s.seat_status === 'SOLD' ? 0.94 : 0.45}
                        >
                          <title>
                            {s.section_name} Row {s.row_label} #{s.seat_number} · {s.seat_status} (Row {Math.round(heat * 100)}% sold)
                          </title>
                        </circle>
                      );
                    })}
                  </svg>
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-zinc-800/80 text-[11px] text-zinc-400">
                    <div className="flex items-center gap-3">
                      <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-[#38BDF8]" /> Cool (&lt;35%)</span>
                      <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-[#10B981]" /> Steady (35–60%)</span>
                      <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-[#F59E0B]" /> Hot (60–80%)</span>
                      <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-[#FF2E54]" /> Peak (80%+)</span>
                      <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-zinc-700" /> Open</span>
                    </div>
                    <span className="font-mono text-white font-semibold tabular-nums">
                      {heatmapData.sold_seats}/{heatmapData.total_seats} sold ({heatmapData.occupancy_pct}%)
                    </span>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  {(heatmapData.sections || []).map((sec: any) => (
                    <div key={sec.section_name} className="p-3 rounded-md bg-zinc-900/70 border border-zinc-800 text-xs">
                      <div className="flex items-center justify-between gap-2 mb-1">
                        <span className="font-semibold text-white truncate">{sec.section_name}</span>
                        <span className="font-mono font-bold text-white tabular-nums">{sec.occupancy_pct}%</span>
                      </div>
                      <div className="h-1.5 rounded-full bg-zinc-800 overflow-hidden mb-1.5">
                        <div
                          className="h-full rounded-full"
                          style={{
                            width: `${Math.max(sec.occupancy_pct, 4)}%`,
                            backgroundColor: sec.occupancy_pct >= 80 ? '#FF2E54' : sec.color_hex,
                          }}
                        />
                      </div>
                      <div className="text-[11px] text-zinc-400 tabular-nums">
                        {sec.sold_seats}/{sec.total_seats} sold · {formatUZS(sec.est_revenue)}
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>

          <div className="bg-[#121216] rounded-lg border border-zinc-800 p-5 space-y-4">
            <div>
              <h2 className="font-display font-bold text-base text-white flex items-center gap-2">
                <Zap className="w-4 h-4 text-amber-400" />
                Dynamic Surge Pricing
              </h2>
              <p className="text-xs text-zinc-400 mt-0.5">
                Adjust base tier prices live &amp; push updates instantly to all open buyer Seat Maps via WebSocket.
              </p>
            </div>

            {heatmapData && (
              <>
                <div className="p-3.5 rounded-md bg-zinc-900/80 border border-zinc-800 space-y-1">
                  <div className="text-[11px] text-zinc-400">Current Base Price</div>
                  <div className="font-display font-extrabold text-2xl text-white tabular-nums">
                    {formatUZS(heatmapData.event.base_price)}
                  </div>
                  <div className="text-[11px] text-amber-300 pt-1">
                    {heatmapData.recommendation?.label}
                  </div>
                </div>

                <div className="space-y-2">
                  <button
                    disabled={heatmapBusy}
                    onClick={() => handleApplyDynamicPricing({ pct_change: 10 })}
                    className="w-full py-2.5 px-3 rounded-md bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/40 text-amber-200 text-xs font-semibold flex items-center justify-between"
                  >
                    <span>Apply +10% Surge Lift</span>
                    <span className="font-mono">+10%</span>
                  </button>
                  <button
                    disabled={heatmapBusy}
                    onClick={() => handleApplyDynamicPricing({ pct_change: 20 })}
                    className="w-full py-2.5 px-3 rounded-md bg-[#FF2E54]/15 hover:bg-[#FF2E54]/25 border border-[#FF2E54]/40 text-rose-200 text-xs font-semibold flex items-center justify-between"
                  >
                    <span>Apply +20% Peak Demand Surge</span>
                    <span className="font-mono">+20%</span>
                  </button>
                  <button
                    disabled={heatmapBusy}
                    onClick={() => handleApplyDynamicPricing({ pct_change: -15 })}
                    className="w-full py-2.5 px-3 rounded-md bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/40 text-emerald-200 text-xs font-semibold flex items-center justify-between"
                  >
                    <span>Apply -15% Flash Price Drop</span>
                    <span className="font-mono">-15%</span>
                  </button>
                </div>

                <div className="pt-3 border-t border-zinc-800 space-y-2.5">
                  <div className="text-xs font-semibold text-white">Set Exact Base Price (UZS)</div>
                  <div className="flex gap-2">
                    <input
                      type="number"
                      min={30000}
                      max={5000000}
                      step={5000}
                      value={customBasePrice}
                      onChange={(e) => setCustomBasePrice(e.target.value)}
                      placeholder={String(heatmapData.event.base_price)}
                      className="flex-1 h-9 px-3 rounded bg-zinc-900 border border-zinc-800 text-xs text-white tabular-nums focus:border-zinc-500 focus:outline-none"
                    />
                    <button
                      type="button"
                      disabled={heatmapBusy || !Number(customBasePrice)}
                      onClick={() => {
                        handleApplyDynamicPricing({ new_base_price: Number(customBasePrice) });
                        setCustomBasePrice('');
                      }}
                      className="px-3.5 h-9 rounded bg-zinc-800 hover:bg-zinc-700 disabled:opacity-40 text-white text-xs font-semibold"
                    >
                      Set
                    </button>
                  </div>
                </div>

                <div className="pt-3 border-t border-zinc-800">
                  <div className="text-xs font-semibold text-white mb-2">1-Click Flash Promo Campaign</div>
                  <button
                    disabled={heatmapBusy}
                    onClick={() =>
                      handleApplyDynamicPricing({
                        flash_promo_code: `FLASH${heatmapEventId}20`,
                        flash_discount_pct: 20,
                      })
                    }
                    className="w-full py-2.5 rounded-md bg-white hover:bg-zinc-200 text-zinc-950 text-xs font-bold"
                  >
                    Launch FLASH{heatmapEventId}20 (-20% Off)
                  </button>
                </div>
              </>
            )}
          </div>
        </section>
      )}

      {/* TAB 2: Managed Events Table */}
      {studioTab === 'events' && (
        <section className="bg-[#121216] rounded-lg border border-zinc-800 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-zinc-900/90 text-zinc-400 border-b border-zinc-800">
                <tr>
                  <th className="px-4 py-3 font-semibold">Show</th>
                  <th className="px-4 py-3 font-semibold">Venue</th>
                  <th className="px-4 py-3 font-semibold">Base Price</th>
                  <th className="px-4 py-3 font-semibold">Sold / Left</th>
                  <th className="px-4 py-3 font-semibold">Status</th>
                  <th className="px-4 py-3 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-800/80">
                {allEvents.map((ev) => (
                  <tr key={ev.event_id} className="hover:bg-zinc-900/50">
                    <td className="px-4 py-3">
                      <div className="font-semibold text-white">{ev.title}</div>
                      <div className="text-[11px] text-zinc-500 font-mono">
                        {ev.event_code} — {ev.event_date}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-zinc-300">{ev.venue_name}</td>
                    <td className="px-4 py-3 font-semibold text-white tabular-nums">{formatUZS(ev.base_price)}</td>
                    <td className="px-4 py-3 tabular-nums">
                      <span className="font-bold text-white">{ev.sold_seats}</span>
                      <span className="text-zinc-500"> / {ev.seats_left} left</span>
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`px-2 py-0.5 rounded font-semibold text-[10px] uppercase ${
                          ev.status === 'ON_SALE'
                            ? 'bg-emerald-950/70 text-emerald-400 border border-emerald-800/70'
                            : ev.status === 'CANCELLED'
                            ? 'bg-rose-950/70 text-rose-400 border border-rose-800/70'
                            : 'bg-zinc-800 text-zinc-400'
                        }`}
                      >
                        {ev.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          onClick={() => handleDownloadCsv(ev)}
                          className="p-1.5 rounded border border-zinc-800 hover:border-zinc-600 text-zinc-300"
                          title="Export attendee CSV"
                        >
                          <Download className="w-3.5 h-3.5" />
                        </button>
                        <button
                          onClick={() => openEditModal(ev)}
                          className="p-1.5 rounded border border-zinc-800 hover:border-zinc-600 text-zinc-300"
                          title="Edit event"
                        >
                          <Edit3 className="w-3.5 h-3.5" />
                        </button>
                        {ev.status === 'ON_SALE' && (
                          <button
                            onClick={() => setConfirmAction({ kind: 'cancel', event: ev })}
                            className="px-2.5 py-1 rounded border border-rose-900/70 bg-rose-950/40 hover:bg-rose-950/80 text-rose-300 text-[11px] font-semibold inline-flex items-center gap-1"
                          >
                            <Ban className="w-3 h-3" />
                            Cancel &amp; Refund
                          </button>
                        )}
                        {user?.role === 'ADMIN' && (
                          <button
                            onClick={() => setConfirmAction({ kind: 'delete', event: ev })}
                            className="p-1.5 rounded border border-zinc-800 hover:border-rose-700 hover:text-rose-400 text-zinc-500"
                            title="Delete event"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* TAB 3: Live Turnstile Camera QR Scanner, LAN Multi-Device Demo & Promos */}
      {studioTab === 'gate' && (
        <section className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="bg-[#121216] rounded-lg border border-zinc-800 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
              <h2 className="font-display font-bold text-base text-white flex items-center gap-2">
                <QrCode className="w-4 h-4 text-emerald-400" />
                {t('turnstileGate')}
              </h2>
              <div className="flex items-center gap-2">
                <label className="inline-flex items-center gap-1.5 text-[11px] text-zinc-400 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={autoCheckin}
                    onChange={(e) => setAutoCheckin(e.target.checked)}
                    className="accent-emerald-500"
                  />
                  <span>Auto Check-In</span>
                </label>
                {!cameraOn ? (
                  <button
                    type="button"
                    onClick={startCameraScanner}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-[#FF2E54] hover:bg-[#E11D48] text-white text-xs font-semibold"
                  >
                    <Camera className="w-3.5 h-3.5" />
                    <span>{t('cameraScanner')}</span>
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={stopCamera}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-zinc-800 hover:bg-zinc-700 text-white text-xs font-semibold"
                  >
                    <CameraOff className="w-3.5 h-3.5" />
                    <span>{t('stopCamera')}</span>
                  </button>
                )}
              </div>
            </div>

            <p className="text-xs text-zinc-400 mb-3">
              Point webcam at any guest phone showing a STAGEPASS QR pass, or type a pass code manually to validate gate entry.
            </p>

            {cameraOn && (
              <div className="relative mb-4 rounded-lg overflow-hidden bg-black border border-zinc-700 aspect-video">
                <video ref={videoRef} muted playsInline className="w-full h-full object-cover" />
                <canvas ref={canvasRef} className="hidden" />
                <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
                  <div className="w-44 h-44 rounded-xl border-2 border-[#FF2E54] shadow-[0_0_0_9999px_rgba(0,0,0,0.45)]" />
                </div>
                <span className="absolute bottom-2.5 left-3 px-2 py-0.5 rounded bg-black/70 text-[11px] font-mono text-emerald-400 inline-flex items-center gap-1.5">
                  <Volume2 className="w-3 h-3" />
                  Live QR Decoder Active
                </span>
              </div>
            )}

            {cameraError && (
              <div className="mb-3 p-2.5 rounded bg-amber-950/50 border border-amber-800/70 text-xs text-amber-200">
                {cameraError}
              </div>
            )}

            <form onSubmit={handleVerifyCode} className="flex gap-2 mb-2.5">
              <div className="relative flex-1">
                <Search className="w-3.5 h-3.5 text-zinc-500 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={scanCode}
                  onChange={(e) => setScanCode(e.target.value.toUpperCase())}
                  placeholder="SP-5001"
                  className="w-full h-9 pl-8 pr-3 rounded bg-zinc-900 border border-zinc-800 text-xs font-mono text-white uppercase focus:border-zinc-500 focus:outline-none"
                />
              </div>
              <button type="submit" className="px-4 h-9 rounded bg-white hover:bg-zinc-200 text-zinc-950 text-xs font-semibold">
                Scan
              </button>
            </form>

            {/* Quick Gate Verification Shortcuts */}
            <div className="flex flex-wrap gap-1.5 mb-3">
              {(overview?.recent_tickets || []).find((t: any) => t.ticket_status === 'VALID') && (
                <button
                  type="button"
                  onClick={() => {
                    const v = (overview?.recent_tickets || []).find((t: any) => t.ticket_status === 'VALID');
                    if (v) runVerifyAndTurnstile(v.ticket_code);
                  }}
                  className="text-[11px] font-medium px-2.5 py-1 rounded bg-emerald-950/50 border border-emerald-800/70 text-emerald-300 hover:bg-emerald-950"
                >
                  Verify Next Valid Pass
                </button>
              )}
              {(overview?.recent_tickets || []).find((t: any) => t.ticket_status === 'USED') && (
                <button
                  type="button"
                  onClick={() => {
                    const u = (overview?.recent_tickets || []).find((t: any) => t.ticket_status === 'USED');
                    if (u) runVerifyAndTurnstile(u.ticket_code);
                  }}
                  className="text-[11px] font-medium px-2.5 py-1 rounded bg-rose-950/50 border border-rose-800/70 text-rose-300 hover:bg-rose-950"
                >
                  Test Duplicate Rejection
                </button>
              )}
            </div>

            {turnstileStatus === 'GRANTED' && verifiedTicket && (
              <div className="mb-4 p-4 rounded-lg bg-emerald-500/15 border-2 border-emerald-500 text-xs flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <div className="text-[11px] font-extrabold uppercase tracking-wider text-emerald-400">
                    ENTRY GRANTED — TURNSTILE OPEN
                  </div>
                  <div className="font-bold text-white text-sm mt-0.5">
                    {verifiedTicket.holder_name} — <span className="font-mono text-emerald-300">{verifiedTicket.ticket_code}</span>
                  </div>
                  <div className="text-zinc-300 truncate mt-0.5">
                    {verifiedTicket.event_title} · {verifiedTicket.section_name} Row {verifiedTicket.row_label} #{verifiedTicket.seat_number}
                  </div>
                </div>
                {verifiedTicket.ticket_status === 'VALID' ? (
                  <button
                    onClick={() => handleCheckIn(verifiedTicket.ticket_id)}
                    className="px-3 py-1.5 rounded bg-emerald-500 hover:bg-emerald-400 text-zinc-950 font-bold shrink-0"
                  >
                    Confirm Entry
                  </button>
                ) : (
                  <span className="px-2.5 py-1 rounded bg-emerald-500 text-zinc-950 font-extrabold text-[10px] uppercase shrink-0">
                    CHECKED IN
                  </span>
                )}
              </div>
            )}

            {turnstileStatus === 'DENIED' && (
              <div className="mb-4 p-4 rounded-lg bg-rose-500/15 border-2 border-[#FF2E54] text-xs">
                <div className="text-[11px] font-extrabold uppercase tracking-wider text-[#FF2E54]">
                  ACCESS DENIED — GATE LOCKED
                </div>
                <div className="text-rose-100 mt-1 font-medium">{scanError || 'Invalid or already used ticket.'}</div>
              </div>
            )}

            {scanHistory.length > 0 && (
              <div className="mb-4 rounded-md bg-[#09090B] border border-zinc-800 p-2.5 space-y-1">
                <div className="text-[10px] font-bold uppercase tracking-wider text-zinc-500 mb-1">Live Gate Scan Log</div>
                {scanHistory.slice(0, 4).map((sc, i) => (
                  <div key={i} className="flex items-center justify-between gap-2 text-[11px] font-mono">
                    <span className="text-zinc-500">{sc.at}</span>
                    <span className="text-white font-semibold">{sc.code}</span>
                    <span className="text-zinc-400 truncate flex-1">{sc.holder}</span>
                    <span className={sc.ok ? 'text-emerald-400 font-bold' : 'text-[#FF2E54] font-bold'}>
                      {sc.ok ? 'GRANTED' : `DENIED (${sc.reason})`}
                    </span>
                  </div>
                ))}
              </div>
            )}

            <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
              {(overview?.recent_tickets || []).slice(0, 8).map((t: any) => (
                <div
                  key={t.ticket_id}
                  className="flex items-center justify-between gap-2 px-3 py-2 rounded bg-zinc-900/70 border border-zinc-800/80 text-xs"
                >
                  <div className="min-w-0">
                    <div className="font-semibold text-white truncate">
                      {t.holder_name} <span className="font-mono text-zinc-400 ml-1">{t.ticket_code}</span>
                    </div>
                    <div className="text-[11px] text-zinc-500 truncate">
                      {t.event_code} — {t.section_name} Row {t.row_label} #{t.seat_number}
                    </div>
                  </div>
                  {t.ticket_status === 'VALID' ? (
                    <button
                      onClick={() => handleCheckIn(t.ticket_id)}
                      className="px-3 py-1 rounded bg-emerald-500 hover:bg-emerald-400 text-zinc-950 font-semibold text-[11px] shrink-0"
                    >
                      Scan In
                    </button>
                  ) : (
                    <span className="px-2 py-0.5 rounded bg-zinc-800 text-zinc-400 font-semibold text-[10px] uppercase shrink-0">
                      {t.ticket_status}
                    </span>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="bg-[#121216] rounded-lg border border-zinc-800 p-5">
            <h2 className="font-display font-bold text-base text-white mb-3 flex items-center gap-2">
              <Tag className="w-4 h-4 text-[#FF2E54]" />
              Promo Codes
            </h2>
            <form onSubmit={handleCreatePromo} className="grid grid-cols-2 sm:grid-cols-12 gap-2 mb-4 items-end">
              <div className="sm:col-span-3">
                <label className="block text-[10px] font-semibold uppercase text-zinc-500 mb-1">Code</label>
                <input
                  type="text"
                  required
                  placeholder="CODE25"
                  value={promoForm.code}
                  onChange={(e) => setPromoForm({ ...promoForm, code: e.target.value.toUpperCase() })}
                  className="w-full h-9 px-2.5 rounded bg-zinc-900 border border-zinc-800 text-xs text-white uppercase font-mono focus:border-zinc-500 focus:outline-none"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="block text-[10px] font-semibold uppercase text-zinc-500 mb-1">Off %</label>
                <input
                  type="number"
                  min={1}
                  max={80}
                  required
                  value={promoForm.discount_pct}
                  onChange={(e) => setPromoForm({ ...promoForm, discount_pct: Number(e.target.value) })}
                  className="w-full h-9 px-2.5 rounded bg-zinc-900 border border-zinc-800 text-xs text-white tabular-nums focus:border-zinc-500 focus:outline-none"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="block text-[10px] font-semibold uppercase text-zinc-500 mb-1">Limit</label>
                <input
                  type="number"
                  min={1}
                  required
                  value={promoForm.max_uses}
                  onChange={(e) => setPromoForm({ ...promoForm, max_uses: Number(e.target.value) })}
                  className="w-full h-9 px-2.5 rounded bg-zinc-900 border border-zinc-800 text-xs text-white tabular-nums focus:border-zinc-500 focus:outline-none"
                />
              </div>
              <div className="sm:col-span-3">
                <label className="block text-[10px] font-semibold uppercase text-zinc-500 mb-1">Expires</label>
                <input
                  type="date"
                  required
                  value={promoForm.expires_at}
                  onChange={(e) => setPromoForm({ ...promoForm, expires_at: e.target.value })}
                  className="w-full h-9 px-2 rounded bg-zinc-900 border border-zinc-800 text-xs text-white tabular-nums focus:border-zinc-500 focus:outline-none"
                />
              </div>
              <div className="col-span-2 sm:col-span-2">
                <button type="submit" className="w-full h-9 rounded bg-white hover:bg-zinc-200 text-zinc-950 text-xs font-semibold">
                  Add
                </button>
              </div>
            </form>

            <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
              {(overview?.promos || []).map((p: any) => {
                const isExpired = p.expires_at < new Date().toISOString().slice(0, 10);
                const isFull = p.used_count >= p.max_uses;
                const stateLabel = !p.is_active ? 'PAUSED' : isExpired ? 'EXPIRED' : isFull ? 'FULL' : 'ACTIVE';
                return (
                  <div
                    key={p.promo_id}
                    className={`flex flex-wrap items-center justify-between gap-2 px-3 py-2.5 rounded bg-zinc-900/70 border border-zinc-800/80 text-xs ${
                      !p.is_active || isExpired ? 'opacity-70' : ''
                    }`}
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono font-bold text-white">{p.code}</span>
                      <span className="text-emerald-400 font-semibold">-{p.discount_pct}%</span>
                      <span
                        className={`px-1.5 py-0.5 rounded text-[10px] font-semibold ${
                          stateLabel === 'ACTIVE'
                            ? 'bg-emerald-950/60 text-emerald-300'
                            : stateLabel === 'PAUSED'
                            ? 'bg-amber-950/60 text-amber-300'
                            : 'bg-zinc-800 text-zinc-400'
                        }`}
                      >
                        {stateLabel}
                      </span>
                      <span className="text-zinc-500 text-[11px]">exp {p.expires_at}</span>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <span className="font-mono text-zinc-300 tabular-nums mr-1">
                        {p.used_count}/{p.max_uses}
                      </span>
                      <button
                        type="button"
                        onClick={() => handleTogglePromo(p)}
                        title={p.is_active ? 'Pause promo' : 'Resume promo'}
                        className="p-1 rounded bg-zinc-800 hover:bg-zinc-700 text-zinc-200"
                      >
                        {p.is_active ? <Pause className="w-3 h-3" /> : <Play className="w-3 h-3 text-emerald-400" />}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleBumpPromoLimit(p)}
                        title="Add +25 max uses"
                        className="px-1.5 py-0.5 rounded bg-zinc-800 hover:bg-zinc-700 text-[10px] font-mono text-zinc-200"
                      >
                        +25
                      </button>
                      {user?.role === 'ADMIN' && (
                        <button
                          type="button"
                          onClick={() => handleDeletePromo(p)}
                          title="Delete promo (FK protected)"
                          className="p-1 rounded bg-zinc-800 hover:bg-rose-950 text-zinc-400 hover:text-[#FF2E54]"
                        >
                          <Trash2 className="w-3 h-3" />
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Multi-Device Wi-Fi Live Demo Card */}
            {lanInfo && (
              <div className="mt-5 pt-5 border-t border-zinc-800">
                <div className="flex items-start gap-4 p-3.5 rounded-lg bg-[#09090B] border border-zinc-800">
                  <div className="bg-white p-1.5 rounded shrink-0">
                    <QrCodeSvg value={lanInfo.event1_url} size={82} />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="text-xs font-bold text-white flex items-center gap-1.5">
                      <Smartphone className="w-3.5 h-3.5 text-[#FF2E54]" />
                      <span>{t('lanDemoTitle')}</span>
                    </div>
                    <p className="text-[11px] text-zinc-400 mt-1 leading-relaxed">
                      Scan on any phone connected to the same Wi-Fi to join Event #1 live &amp; test real-time WebSocket seat locks together!
                    </p>
                    <div className="mt-2 flex items-center gap-2">
                      <code className="text-[11px] font-mono text-emerald-300 bg-zinc-900 px-2 py-1 rounded truncate">
                        {lanInfo.lan_url}
                      </code>
                      <button
                        type="button"
                        onClick={() => {
                          navigator.clipboard?.writeText(lanInfo.lan_url);
                          setCopiedLan(true);
                          setTimeout(() => setCopiedLan(false), 1500);
                        }}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded border border-zinc-700 bg-zinc-900 hover:bg-zinc-800 text-[11px] text-zinc-200 shrink-0"
                      >
                        {copiedLan ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
                        <span>{copiedLan ? 'Copied' : 'Copy'}</span>
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
        </section>
      )}

      {/* TAB 4: Admin Platform User & Role Management (Strictly ADMIN only) */}
      {studioTab === 'users' && user?.role === 'ADMIN' && (
        <AdminUsersPanel currentUser={user} onFeedback={(fb) => setFeedback(fb)} />
      )}

      {/* Confirm Destructive Event Action Modal */}
      {confirmAction && (
        <div
          onClick={() => setConfirmAction(null)}
          className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="bg-[#121216] rounded-xl border border-zinc-800 max-w-md w-full p-6 shadow-2xl"
          >
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-display font-bold text-lg text-white">
                {confirmAction.kind === 'cancel' ? 'Cancel Event & Refund Buyers?' : 'Delete Event Permanently?'}
              </h3>
              <button onClick={() => setConfirmAction(null)} className="text-zinc-500 hover:text-white" aria-label="Close">
                <X className="w-5 h-5" />
              </button>
            </div>
            <p className="text-xs text-zinc-400 leading-relaxed mb-5">
              {confirmAction.kind === 'cancel' ? (
                <>
                  Cancelling <strong className="text-white">{confirmAction.event.title}</strong> ({confirmAction.event.event_code}) marks
                  the event CANCELLED and atomically refunds all{' '}
                  <strong className="text-white">{confirmAction.event.sold_seats} active pass(es)</strong> back to customer wallets.
                </>
              ) : (
                <>
                  Deleting <strong className="text-white">{confirmAction.event.title}</strong> ({confirmAction.event.event_code}) permanently
                  removes this event record. Events with existing orders remain protected by FK constraints.
                </>
              )}
            </p>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmAction(null)}
                className="px-4 py-2 rounded-md border border-zinc-800 text-xs font-semibold text-zinc-300 hover:bg-zinc-800"
              >
                Keep Event
              </button>
              <button
                type="button"
                disabled={actionBusy}
                onClick={() =>
                  confirmAction.kind === 'cancel'
                    ? handleCancelBulkRefund(confirmAction.event)
                    : handleDeleteEvent(confirmAction.event)
                }
                className="px-5 py-2 rounded-md bg-[#FF2E54] hover:bg-[#E11D48] disabled:opacity-50 text-white text-xs font-semibold"
              >
                {actionBusy
                  ? 'Processing...'
                  : confirmAction.kind === 'cancel'
                  ? 'Confirm Cancel & Refund'
                  : 'Confirm Delete'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Create / Edit Event Modal */}
      {modalOpen && (
        <div
          onClick={() => setModalOpen(false)}
          className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="bg-[#121216] rounded-xl border border-zinc-800 max-w-lg w-full p-6 shadow-2xl max-h-[90vh] overflow-y-auto"
          >
            <div className="flex items-center justify-between mb-4">
              <h3 className="font-display font-bold text-lg text-white">
                {editingEvent ? `Edit ${editingEvent.event_code}` : 'Publish Live Event'}
              </h3>
              <button onClick={() => setModalOpen(false)} className="text-zinc-500 hover:text-white" aria-label="Close">
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleSaveEvent} className="space-y-3.5 text-sm">
              <div>
                <label className="block text-xs text-zinc-400 mb-1">Event Title</label>
                <input
                  type="text"
                  required
                  value={form.title}
                  onChange={(e) => setForm({ ...form, title: e.target.value })}
                  placeholder="Silk Road Symphony Night"
                  className="w-full h-10 px-3 rounded-md bg-zinc-900 border border-zinc-800 text-white focus:border-zinc-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs text-zinc-400 mb-1">Artist / Performer</label>
                <input
                  type="text"
                  required
                  value={form.artist}
                  onChange={(e) => setForm({ ...form, artist: e.target.value })}
                  className="w-full h-10 px-3 rounded-md bg-zinc-900 border border-zinc-800 text-white focus:border-zinc-500 focus:outline-none"
                />
              </div>
              {!editingEvent && (
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs text-zinc-400 mb-1">Venue</label>
                    <select
                      value={form.venue_id}
                      onChange={(e) => setForm({ ...form, venue_id: Number(e.target.value) })}
                      className="w-full h-10 px-3 rounded-md bg-zinc-900 border border-zinc-800 text-white"
                    >
                      {venues.map((v) => (
                        <option key={v.venue_id} value={v.venue_id}>
                          {v.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs text-zinc-400 mb-1">Category</label>
                    <select
                      value={form.category_id}
                      onChange={(e) => setForm({ ...form, category_id: Number(e.target.value) })}
                      className="w-full h-10 px-3 rounded-md bg-zinc-900 border border-zinc-800 text-white"
                    >
                      {categories.map((c) => (
                        <option key={c.category_id} value={c.category_id}>
                          {c.name}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
              )}
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs text-zinc-400 mb-1">Date &amp; Time</label>
                  <input
                    type="text"
                    required
                    value={form.event_date}
                    onChange={(e) => setForm({ ...form, event_date: e.target.value })}
                    className="w-full h-10 px-3 rounded-md bg-zinc-900 border border-zinc-800 text-white font-mono text-xs"
                  />
                </div>
                <div>
                  <label className="block text-xs text-zinc-400 mb-1">Base Price (UZS)</label>
                  <input
                    type="number"
                    min={25000}
                    step={5000}
                    required
                    value={form.base_price}
                    onChange={(e) => setForm({ ...form, base_price: Number(e.target.value) })}
                    className="w-full h-10 px-3 rounded-md bg-zinc-900 border border-zinc-800 text-white tabular-nums"
                  />
                </div>
              </div>
              {!editingEvent && (
                <div>
                  <label className="block text-xs text-zinc-400 mb-1">Poster</label>
                  <select
                    value={form.poster_url}
                    onChange={(e) => setForm({ ...form, poster_url: e.target.value })}
                    className="w-full h-10 px-3 rounded-md bg-zinc-900 border border-zinc-800 text-white"
                  >
                    {POSTER_CHOICES.map((p) => (
                      <option key={p.url} value={p.url}>
                        {p.label}
                      </option>
                    ))}
                  </select>
                </div>
              )}
              <div>
                <label className="block text-xs text-zinc-400 mb-1">Description</label>
                <textarea
                  rows={3}
                  required
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                  className="w-full p-3 rounded-md bg-zinc-900 border border-zinc-800 text-white"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setModalOpen(false)}
                  className="px-4 py-2 rounded-md border border-zinc-800 text-zinc-300 text-xs font-semibold hover:bg-zinc-800"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-5 py-2 rounded-md bg-[#FF2E54] hover:bg-[#E11D48] text-white text-xs font-semibold"
                >
                  {editingEvent ? 'Save Changes' : 'Publish Event'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </main>
  );
};
