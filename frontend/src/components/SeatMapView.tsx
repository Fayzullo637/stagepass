import React, { useEffect, useState, useMemo, useRef, useCallback } from 'react';
import {
  ArrowLeft,
  Wallet,
  Plus,
  Minus,
  RotateCcw,
  Ticket,
  X,
  CheckCircle2,
  AlertTriangle,
  Star,
  Calendar,
  MapPin,
  Heart,
  Car,
  Zap,
  BookOpen,
  Coffee,
  Check,
  ChevronDown,
  Map as MapIcon,
  List,
  Clock,
  Users,
  Repeat,
  Award,
  Bell,
  Box,
} from 'lucide-react';
import type {
  AddonItem,
  EventCatalogItem,
  ReviewItem,
  ScheduleSlot,
  SeatItem,
  SeatTier,
  User,
} from '../types';
import { apiFetch, formatUZS, parseEventDateBadge } from '../api';
import { QrCodeSvg } from './QrCodeSvg';
import { useI18n } from '../i18n';

interface SeatMapViewProps {
  eventId: number;
  user: User | null;
  isSaved: boolean;
  onToggleSave: (eventId: number) => Promise<void>;
  onBack: () => void;
  onRefreshUser: () => Promise<void>;
  onGoMyTickets: () => void;
  onOpenWallet: () => void;
  onRequireAuth: () => void;
}

interface DirectoryUser {
  user_id: number;
  username: string;
  full_name: string;
  role: string;
}

export const SeatMapView: React.FC<SeatMapViewProps> = ({
  eventId,
  user,
  isSaved,
  onToggleSave,
  onBack,
  onRefreshUser,
  onGoMyTickets,
  onOpenWallet,
  onRequireAuth,
}) => {
  const { t } = useI18n();
  const [event, setEvent] = useState<EventCatalogItem | null>(null);
  const [tiers, setTiers] = useState<SeatTier[]>([]);
  const [seats, setSeats] = useState<SeatItem[]>([]);
  const [addons, setAddons] = useState<AddonItem[]>([]);
  const [selectedAddonIds, setSelectedAddonIds] = useState<number[]>([]);
  const [addonsOpen, setAddonsOpen] = useState(false);
  const [reviews, setReviews] = useState<ReviewItem[]>([]);
  const [schedule, setSchedule] = useState<ScheduleSlot[]>([]);
  const [attendees, setAttendees] = useState<string[]>([]);
  const [goingCount, setGoingCount] = useState<number>(0);
  const [waitlistJoined, setWaitlistJoined] = useState(false);
  const [loading, setLoading] = useState(true);

  // Real-time WebSocket & 5-minute Seat Hold Timer
  const [wsLive, setWsLive] = useState(false);
  const [activeViewers, setActiveViewers] = useState(1);
  const [holdSecondsLeft, setHoldSecondsLeft] = useState<number>(0);
  const hasActiveHoldRef = useRef<boolean>(false);
  const lastSelfHoldAtRef = useRef<number>(0);
  const validSeatIdsRef = useRef<Set<number>>(new Set());
  const wsRefreshTimerRef = useRef<number | null>(null);

  // Interactive Box Office State
  const [pickerMode, setPickerMode] = useState<'map' | 'list'>('map');
  const [is3D, setIs3D] = useState<boolean>(false);
  const [ticketQty, setTicketQty] = useState<number>(2);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [activeResaleSeat, setActiveResaleSeat] = useState<SeatItem | null>(null);
  const [hoveredSeat, setHoveredSeat] = useState<SeatItem | null>(null);
  const [activeTierFilter, setActiveTierFilter] = useState<'ALL' | 'VIP' | 'LOWER' | 'BALCONY' | 'RESALE'>('ALL');
  const [expandedTier, setExpandedTier] = useState<string>('VIP');
  const [zoom, setZoom] = useState<number>(1);
  const [pan, setPan] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [dragging, setDragging] = useState<{ startX: number; startY: number; origX: number; origY: number } | null>(null);
  const [payMethod, setPayMethod] = useState<'WALLET' | 'HUMO' | 'UZCARD' | 'CLICK'>('WALLET');
  const [cardLast4, setCardLast4] = useState('9860 0401 •••• 4821');
  const [clickPhone, setClickPhone] = useState('+998 90 123 45 67');
  const [orderModalOpen, setOrderModalOpen] = useState(false);
  const canvasRef = useRef<HTMLDivElement>(null);

  // Group Split-Bill State
  const [splitMode, setSplitMode] = useState(false);
  const [friendsDir, setFriendsDir] = useState<DirectoryUser[]>([]);
  const [splitAssignees, setSplitAssignees] = useState<Record<number, string>>({});
  const [splitSuccess, setSplitSuccess] = useState<{ split_code: string; organizer_paid: number } | null>(null);

  // Loyalty Points & Promo
  const [redeemPoints, setRedeemPoints] = useState(false);
  const [promoInput, setPromoInput] = useState('');
  const [appliedPromo, setAppliedPromo] = useState<{ code: string; discount_pct: number } | null>(null);
  const [promoMsg, setPromoMsg] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const [submitting, setSubmitting] = useState(false);
  const [checkoutError, setCheckoutError] = useState<string | null>(null);
  const [checkoutResult, setCheckoutResult] = useState<{
    committed: boolean;
    order?: { order_code: string; total_amount: number; discount_amount: number; points_earned?: number };
    tickets?: Array<{
      ticket_id: number;
      ticket_code: string;
      section_name: string;
      row_label: string;
      seat_number: number;
      price_paid: number;
    }>;
  } | null>(null);

  const [reviewRating, setReviewRating] = useState(5);
  const [reviewComment, setReviewComment] = useState('');
  const [reviewSaving, setReviewSaving] = useState(false);

  const refreshSeatsOnly = useCallback(async () => {
    try {
      const seatData = await apiFetch<{ event: EventCatalogItem; tiers: SeatTier[]; seats: SeatItem[]; active_viewers?: number }>(
        `/api/events/${eventId}/seats`
      );
      setEvent(seatData.event);
      setTiers(seatData.tiers);
      setSeats(seatData.seats);
      validSeatIdsRef.current = new Set(seatData.seats.map((s) => s.seat_id));
      if (seatData.active_viewers) setActiveViewers(seatData.active_viewers);
    } catch {
      // ignore transient refresh failure
    }
  }, [eventId]);

  const loadData = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const [seatData, detailData, addonData] = await Promise.all([
        apiFetch<{ event: EventCatalogItem; tiers: SeatTier[]; seats: SeatItem[]; active_viewers?: number }>(
          `/api/events/${eventId}/seats`
        ),
        apiFetch<{
          event: EventCatalogItem;
          reviews: ReviewItem[];
          schedule?: ScheduleSlot[];
          attendees?: string[];
          going_count?: number;
          user_on_waitlist?: boolean;
        }>(`/api/events/${eventId}`),
        apiFetch<AddonItem[]>('/api/addons'),
      ]);
      setEvent(seatData.event);
      setTiers(seatData.tiers);
      setSeats(seatData.seats);
      validSeatIdsRef.current = new Set(seatData.seats.map((s) => s.seat_id));
      if (seatData.active_viewers) setActiveViewers(seatData.active_viewers);
      setReviews(detailData.reviews);
      setSchedule(detailData.schedule || []);
      setAttendees(detailData.attendees || []);
      setGoingCount(detailData.going_count || 0);
      setWaitlistJoined(Boolean(detailData.user_on_waitlist));
      setAddons(addonData);
    } finally {
      if (!silent) setLoading(false);
    }
  }, [eventId]);

  useEffect(() => {
    hasActiveHoldRef.current = false;
    validSeatIdsRef.current = new Set();
    setHoveredSeat(null);
    setSelectedIds([]);
    setActiveResaleSeat(null);
    setSelectedAddonIds([]);
    setAddonsOpen(false);
    setSplitMode(false);
    setSplitSuccess(null);
    setRedeemPoints(false);
    setCheckoutResult(null);
    setCheckoutError(null);
    setAppliedPromo(null);
    setPromoInput('');
    setPromoMsg(null);
    setActiveTierFilter('ALL');
    setZoom(1);
    setPan({ x: 0, y: 0 });
    setHoldSecondsLeft(0);
    setWaitlistJoined(false);
    loadData();
  }, [eventId, loadData]);

  // Load friend directory for Split-Bill picker
  useEffect(() => {
    if (!user) return;
    apiFetch<DirectoryUser[]>('/api/users/directory')
      .then((list) => setFriendsDir(list.filter((u) => u.role === 'CUSTOMER')))
      .catch(() => {});
  }, [user?.user_id]);

  // Live WebSocket room for real-time multi-tab seat locks & bookings (cleanly debounced & leak-free!)
  useEffect(() => {
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${proto}//${window.location.host}/ws/events/${eventId}`;
    let ws: WebSocket | null = null;
    let disposed = false;

    const connectTimer = window.setTimeout(() => {
      if (disposed) return;
      try {
        ws = new WebSocket(wsUrl);
        ws.onopen = () => {
          if (!disposed) setWsLive(true);
        };
        ws.onclose = () => {
          if (!disposed) setWsLive(false);
        };
        ws.onerror = () => {
          if (!disposed) setWsLive(false);
        };
        ws.onmessage = (evt) => {
          if (disposed) return;
          try {
            const data = JSON.parse(evt.data);
            if (data.type === 'connected' && data.viewers) {
              setActiveViewers(data.viewers);
            } else if (data.type === 'seats_updated') {
              // Skip redundant self-echo from our own immediate hold/release call
              if (Date.now() - lastSelfHoldAtRef.current < 450 && (data.reason === 'hold' || data.reason === 'release')) {
                return;
              }
              if (wsRefreshTimerRef.current) window.clearTimeout(wsRefreshTimerRef.current);
              wsRefreshTimerRef.current = window.setTimeout(() => {
                if (!disposed) refreshSeatsOnly();
              }, 200);
            }
          } catch {
            // ignore
          }
        };
      } catch {
        setWsLive(false);
      }
    }, 60);

    return () => {
      disposed = true;
      window.clearTimeout(connectTimer);
      if (wsRefreshTimerRef.current) window.clearTimeout(wsRefreshTimerRef.current);
      if (ws) {
        ws.onopen = null;
        ws.onclose = null;
        ws.onerror = null;
        ws.onmessage = null;
        if (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING) {
          ws.close();
        }
      }
    };
  }, [eventId, refreshSeatsOnly]);

  // Auto-disable Split-Bill if selection drops below 2 seats
  useEffect(() => {
    if (selectedIds.length < 2 && splitMode) {
      setSplitMode(false);
    }
  }, [selectedIds.length, splitMode]);

  // Sync live 5-minute DB seat holds ONLY when user actually selects/releases seats of THIS event
  useEffect(() => {
    if (!user) return;
    if (selectedIds.length === 0) {
      setHoldSecondsLeft(0);
      if (hasActiveHoldRef.current) {
        hasActiveHoldRef.current = false;
        lastSelfHoldAtRef.current = Date.now();
        apiFetch(`/api/events/${eventId}/holds`, { method: 'DELETE' }).catch(() => {});
      }
      return;
    }
    // Guard against stale selectedIds during eventId transition
    const validIds = selectedIds.filter((id) => validSeatIdsRef.current.has(id));
    if (validIds.length === 0) return;

    hasActiveHoldRef.current = true;
    lastSelfHoldAtRef.current = Date.now();
    apiFetch<{ held_seat_ids: number[]; blocked_seat_ids: number[]; ttl_seconds: number }>(
      `/api/events/${eventId}/holds`,
      { method: 'POST', body: JSON.stringify({ seat_ids: validIds }) }
    )
      .then((res) => {
        if (res.held_seat_ids.length > 0) {
          setHoldSecondsLeft(res.ttl_seconds || 300);
        }
        if (res.blocked_seat_ids.length > 0) {
          setCheckoutError('One of those seats was just locked by another buyer.');
          setSelectedIds(res.held_seat_ids);
        }
      })
      .catch(() => {});
  }, [selectedIds, eventId, user?.user_id]);

  // Ticking countdown timer for active seat hold
  useEffect(() => {
    if (holdSecondsLeft <= 0) return;
    const t = setInterval(() => {
      setHoldSecondsLeft((s) => {
        if (s <= 1) {
          setSelectedIds([]);
          return 0;
        }
        return s - 1;
      });
    }, 1000);
    return () => clearInterval(t);
  }, [holdSecondsLeft > 0]);

  // Default friend assignees when splitMode enabled
  useEffect(() => {
    if (!splitMode || selectedIds.length < 2) return;
    setSplitAssignees((prev) => {
      const next: Record<number, string> = { ...prev };
      selectedIds.forEach((sid, idx) => {
        if (!next[sid]) {
          if (idx === 0) next[sid] = 'SELF';
          else next[sid] = friendsDir[(idx - 1) % Math.max(friendsDir.length, 1)]?.username || 'malika';
        }
      });
      return next;
    });
  }, [splitMode, selectedIds, friendsDir]);

  useEffect(() => {
    const el = canvasRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      if (e.ctrlKey) {
        e.preventDefault();
        setZoom((z) => Math.max(0.9, Math.min(2.0, Number((z + (e.deltaY < 0 ? 0.15 : -0.15)).toFixed(2)))));
      }
    };
    el.addEventListener('wheel', onWheel, { passive: false });
    return () => el.removeEventListener('wheel', onWheel);
  }, []);

  const vtype = event?.venue_type || 'ARENA';
  const svgHeight = vtype === 'STADIUM' ? 512 : vtype === 'THEATER' ? 458 : 448;

  const focusTierOnMap = (tierCode: 'ALL' | 'VIP' | 'LOWER' | 'BALCONY' | 'RESALE') => {
    if (tierCode === 'ALL' || activeTierFilter === tierCode) {
      setActiveTierFilter('ALL');
      setZoom(1);
      setPan({ x: 0, y: 0 });
      return;
    }
    setActiveTierFilter(tierCode);
    const tierSeats =
      tierCode === 'RESALE'
        ? seats.filter((s) => Boolean(s.resale_listing_id))
        : seats.filter((s) => s.tier_code === tierCode);
    if (tierSeats.length === 0) return;
    const avgX = tierSeats.reduce((sum, s) => sum + s.x_pos, 0) / tierSeats.length;
    const avgY = tierSeats.reduce((sum, s) => sum + s.y_pos, 0) / tierSeats.length;
    const dx = Math.max(-180, Math.min(180, (500 - avgX) * 0.65));
    const dy = Math.max(-150, Math.min(150, (svgHeight * 0.48 - avgY) * 0.68));
    setZoom(1.48);
    setPan({ x: Math.round(dx), y: Math.round(dy) });
  };

  const rowLabels = useMemo(() => {
    const byRow = new Map<string, SeatItem[]>();
    for (const s of seats) {
      if (!byRow.has(s.row_label)) byRow.set(s.row_label, []);
      byRow.get(s.row_label)!.push(s);
    }
    const labels: Array<{ label: string; x: number; y: number }> = [];
    byRow.forEach((rSeats, label) => {
      if (label.startsWith('BL') || label.startsWith('BR') || label.startsWith('N') || label.startsWith('S')) return;
      const sorted = [...rSeats].sort((a, b) => a.x_pos - b.x_pos);
      const first = sorted[0];
      const last = sorted[sorted.length - 1];
      if (first) labels.push({ label, x: first.x_pos - 22, y: first.y_pos + 3.5 });
      if (last && last !== first) labels.push({ label, x: last.x_pos + 22, y: last.y_pos + 3.5 });
    });
    return labels;
  }, [seats]);

  const seatsByTierAndRow = useMemo(() => {
    const result = new Map<string, Array<{ row: string; seats: SeatItem[]; availableCount: number }>>();
    for (const t of tiers) {
      const tSeats = seats.filter((s) => s.tier_code === t.tier_code);
      const rowMap = new Map<string, SeatItem[]>();
      for (const s of tSeats) {
        if (!rowMap.has(s.row_label)) rowMap.set(s.row_label, []);
        rowMap.get(s.row_label)!.push(s);
      }
      const rows = Array.from(rowMap.entries()).map(([row, rSeats]) => {
        const sorted = [...rSeats].sort((a, b) => a.seat_number - b.seat_number);
        return {
          row,
          seats: sorted,
          availableCount: sorted.filter((x) => x.seat_status === 'AVAILABLE' && x.hold_status !== 'OTHER').length,
        };
      });
      result.set(t.tier_code, rows);
    }
    return result;
  }, [seats, tiers]);

  const selectedSeats = useMemo(
    () => seats.filter((s) => selectedIds.includes(s.seat_id)),
    [seats, selectedIds]
  );

  const selectedAddons = useMemo(
    () => addons.filter((a) => selectedAddonIds.includes(a.addon_id)),
    [addons, selectedAddonIds]
  );

  const resaleSeatsOnMap = useMemo(() => seats.filter((s) => Boolean(s.resale_listing_id)), [seats]);

  const subtotal = useMemo(() => selectedSeats.reduce((acc, s) => acc + s.seat_price, 0), [selectedSeats]);
  const addonsTotal = useMemo(() => selectedAddons.reduce((acc, a) => acc + a.price, 0), [selectedAddons]);
  const promoDiscount = appliedPromo ? Math.round((subtotal * appliedPromo.discount_pct) / 100 / 1000) * 1000 : 0;
  const maxRedeemableUzs = Math.floor((user?.loyalty_points || 0) / 100) * 10000;
  const pointsDiscount = redeemPoints ? Math.min(maxRedeemableUzs, Math.max(0, subtotal - promoDiscount)) : 0;
  const serviceFeeTotal = event ? event.service_fee * selectedSeats.length : 0;
  const grandTotal = Math.max(0, subtotal - promoDiscount - pointsDiscount + serviceFeeTotal + addonsTotal);

  const toggleAddon = (id: number) => {
    setSelectedAddonIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const toggleSeat = (seat: SeatItem) => {
    setCheckoutError(null);
    setCheckoutResult(null);
    setSplitSuccess(null);

    // Click a purple Verified Resale seat -> inspect & buy right in the checkout drawer!
    if (seat.resale_listing_id) {
      setSelectedIds([]);
      setSplitMode(false);
      setActiveResaleSeat(activeResaleSeat?.seat_id === seat.seat_id ? null : seat);
      return;
    }

    if (seat.seat_status === 'SOLD' || seat.hold_status === 'OTHER') return;

    setActiveResaleSeat(null);
    setSelectedIds((prev) => {
      if (prev.includes(seat.seat_id)) return prev.filter((id) => id !== seat.seat_id);
      if (prev.length >= 6) {
        setCheckoutError('Maximum 6 seats per order.');
        return prev;
      }
      return [...prev, seat.seat_id];
    });
  };

  const pickBestAdjacent = (qty: number, tierOverride?: string, rowOverride?: string) => {
    setCheckoutError(null);
    setCheckoutResult(null);
    setActiveResaleSeat(null);
    setSplitSuccess(null);
    const filterTier = tierOverride ?? activeTierFilter;
    const pool = seats.filter(
      (s) =>
        s.seat_status === 'AVAILABLE' &&
        s.hold_status !== 'OTHER' &&
        (filterTier === 'ALL' || s.tier_code === filterTier) &&
        (!rowOverride || s.row_label === rowOverride)
    );
    const byRow = new Map<string, SeatItem[]>();
    for (const s of pool) {
      if (!byRow.has(s.row_label)) byRow.set(s.row_label, []);
      byRow.get(s.row_label)!.push(s);
    }

    let bestBlock: SeatItem[] | null = null;
    let bestScore = Infinity;

    byRow.forEach((rSeats) => {
      const sorted = [...rSeats].sort((a, b) => a.seat_number - b.seat_number);
      for (let i = 0; i <= sorted.length - qty; i++) {
        const block = sorted.slice(i, i + qty);
        let contiguous = true;
        for (let k = 1; k < block.length; k++) {
          if (block[k].seat_number !== block[k - 1].seat_number + 1) {
            contiguous = false;
            break;
          }
        }
        if (contiguous) {
          const midX = (block[0].x_pos + block[block.length - 1].x_pos) / 2;
          const score = block[0].display_order * 400 + Math.abs(midX - 500);
          if (score < bestScore) {
            bestScore = score;
            bestBlock = block;
          }
        }
      }
    });

    if (bestBlock) {
      setSelectedIds((bestBlock as SeatItem[]).map((s) => s.seat_id));
    } else if (pool.length >= 1) {
      setSelectedIds(pool.slice(0, qty).map((s) => s.seat_id));
    } else {
      setCheckoutError('No available seats left in this section.');
    }
  };

  const handleApplyPromo = async () => {
    const code = promoInput.trim().toUpperCase();
    if (!code) return;
    setPromoMsg(null);
    try {
      const res = await apiFetch<{ valid: boolean; code: string; discount_pct: number }>(
        '/api/promos/validate',
        { method: 'POST', body: JSON.stringify({ code }) }
      );
      setAppliedPromo({ code: res.code, discount_pct: res.discount_pct });
      setPromoMsg({ type: 'ok', text: `${res.code} (-${res.discount_pct}%)` });
    } catch (err: any) {
      setAppliedPromo(null);
      setPromoMsg({ type: 'err', text: err.message });
    }
  };

  const handleCheckout = async () => {
    if (!user) {
      onRequireAuth();
      return;
    }
    if (!event || selectedIds.length === 0) return;

    // Group Split-Bill Submission
    if (splitMode && selectedIds.length >= 2) {
      setSubmitting(true);
      setCheckoutError(null);
      try {
        const shares = selectedIds.map((sid, idx) => ({
          seat_id: sid,
          recipient: idx === 0 ? 'SELF' : splitAssignees[sid] || 'malika',
        }));
        const res = await apiFetch<{ split_code: string; organizer_paid: number }>('/api/splits', {
          method: 'POST',
          body: JSON.stringify({ event_id: event.event_id, shares }),
        });
        setSplitSuccess(res);
        setSelectedIds([]);
        setSplitMode(false);
        await Promise.all([loadData(true), onRefreshUser()]);
      } catch (err: any) {
        setCheckoutError(err.message);
      } finally {
        setSubmitting(false);
      }
      return;
    }

    // Standard ACID Checkout
    setSubmitting(true);
    setCheckoutError(null);
    setCheckoutResult(null);
    try {
      const res = await apiFetch<any>('/api/checkout', {
        method: 'POST',
        body: JSON.stringify({
          event_id: event.event_id,
          seat_ids: selectedIds,
          addon_ids: selectedAddonIds,
          promo_code: appliedPromo?.code || null,
          redeem_points: redeemPoints,
        }),
      });
      setCheckoutResult(res);
      if (res.committed) {
        setOrderModalOpen(true);
        setSelectedIds([]);
        setSelectedAddonIds([]);
        setAppliedPromo(null);
        setRedeemPoints(false);
        setPromoInput('');
        setPromoMsg(null);
      }
      await Promise.all([loadData(true), onRefreshUser()]);
    } catch (err: any) {
      setCheckoutError(err.message);
      await loadData(true);
    } finally {
      setSubmitting(false);
    }
  };

  const handleBuyActiveResale = async () => {
    if (!user) {
      onRequireAuth();
      return;
    }
    if (!activeResaleSeat?.resale_listing_id) return;
    setSubmitting(true);
    setCheckoutError(null);
    try {
      const res = await apiFetch<any>(`/api/resale/${activeResaleSeat.resale_listing_id}/buy`, { method: 'POST' });
      setCheckoutResult({
        committed: true,
        order: { order_code: res.order_code, total_amount: res.price_paid, discount_amount: 0 },
        tickets: [
          {
            ticket_id: 0,
            ticket_code: res.new_ticket_code,
            section_name: activeResaleSeat.section_name,
            row_label: activeResaleSeat.row_label,
            seat_number: activeResaleSeat.seat_number,
            price_paid: res.price_paid,
          },
        ],
      });
      setOrderModalOpen(true);
      setActiveResaleSeat(null);
      await Promise.all([loadData(true), onRefreshUser()]);
    } catch (err: any) {
      setCheckoutError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleJoinWaitlist = async () => {
    if (!user) {
      onRequireAuth();
      return;
    }
    if (waitlistJoined) {
      await apiFetch(`/api/events/${eventId}/waitlist`, { method: 'DELETE' });
      setWaitlistJoined(false);
    } else {
      await apiFetch(`/api/events/${eventId}/waitlist`, {
        method: 'POST',
        body: JSON.stringify({ tier_code: activeTierFilter === 'ALL' || activeTierFilter === 'RESALE' ? 'ANY' : activeTierFilter }),
      });
      setWaitlistJoined(true);
    }
  };

  const handleSubmitReview = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!user) {
      onRequireAuth();
      return;
    }
    if (!reviewComment.trim()) return;
    setReviewSaving(true);
    try {
      await apiFetch(`/api/events/${eventId}/reviews`, {
        method: 'POST',
        body: JSON.stringify({ rating: reviewRating, comment: reviewComment }),
      });
      setReviewComment('');
      await loadData(true);
    } finally {
      setReviewSaving(false);
    }
  };

  if (loading && !event) {
    return (
      <div className="max-w-[1360px] mx-auto px-4 sm:px-6 py-10">
        <div className="h-[580px] rounded-lg bg-zinc-900 animate-pulse" />
      </div>
    );
  }

  if (!event) return null;

  const vipTier = tiers.find((t) => t.tier_code === 'VIP');
  const lowerTier = tiers.find((t) => t.tier_code === 'LOWER');
  const balconyTier = tiers.find((t) => t.tier_code === 'BALCONY');
  const showSeatNums = zoom >= 1.28;

  const tierShortLabel = (t: SeatTier) => {
    if (vtype === 'STADIUM') {
      return t.tier_code === 'VIP' ? 'West VIP' : t.tier_code === 'LOWER' ? 'East Stand' : 'Goal Stands';
    }
    if (vtype === 'THEATER') {
      return t.tier_code === 'VIP' ? 'Royal & VIP' : t.tier_code === 'LOWER' ? 'Parterre' : 'Dress Circle';
    }
    return t.section_name;
  };

  const formatTimer = (sec: number) =>
    `${String(Math.floor(sec / 60)).padStart(2, '0')}:${String(sec % 60).padStart(2, '0')}`;

  return (
    <main className="max-w-[1360px] mx-auto px-4 sm:px-6 py-5 pb-20">
      {/* Compact Event Context Bar */}
      <div className="pb-4 mb-5 border-b border-zinc-800/90 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3.5 min-w-0">
          <button
            onClick={onBack}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-zinc-400 hover:text-white px-2.5 py-1.5 rounded border border-zinc-800 hover:border-zinc-600 transition-colors shrink-0"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>{t('events')}</span>
          </button>
          <img
            src={event.poster_url}
            alt={event.title}
            className="w-12 h-9 rounded object-cover hidden sm:block shrink-0 border border-zinc-800"
          />
          <div className="min-w-0">
            <h1 className="font-display font-bold text-base sm:text-xl text-white truncate">{event.title}</h1>
            <p className="text-xs text-zinc-400 truncate">
              {event.venue_name} — {parseEventDateBadge(event.event_date).formatted}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <button
            onClick={handleJoinWaitlist}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded border text-xs font-medium transition-colors ${
              waitlistJoined
                ? 'border-emerald-800 bg-emerald-950/50 text-emerald-300 hover:bg-emerald-950'
                : 'border-zinc-800 bg-zinc-900 hover:border-zinc-600 text-zinc-200'
            }`}
          >
            <Bell className="w-3.5 h-3.5" />
            <span>{waitlistJoined ? t('onWaitlist') : t('waitlistAlert')}</span>
          </button>
          <button
            onClick={() => onToggleSave(event.event_id)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-zinc-800 bg-zinc-900 hover:border-zinc-600 text-xs font-medium text-zinc-200"
          >
            <Heart className={`w-3.5 h-3.5 ${isSaved ? 'fill-[#FF2E54] text-[#FF2E54]' : 'text-zinc-400'}`} />
            <span className="hidden sm:inline">{isSaved ? t('saved') : t('save')}</span>
          </button>
          {user && (
            <button
              onClick={onOpenWallet}
              className="inline-flex items-center gap-2 px-3 py-1.5 rounded bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-xs font-semibold text-white tabular-nums transition-colors"
              title="Top up wallet"
            >
              <Wallet className="w-3.5 h-3.5 text-emerald-400" />
              <span>{formatUZS(user.wallet_balance)}</span>
              <span className="text-[#FF2E54] font-bold">+</span>
            </button>
          )}
        </div>
      </div>

      {/* Main Split Box Office */}
      <div className="grid grid-cols-1 lg:grid-cols-[1.75fr_1fr] gap-5 items-start">
        {/* LEFT: Interactive 2D/3D Live WebSocket Seat Map OR Section List */}
        <div className="rounded-lg bg-[#121216] border border-zinc-800 overflow-hidden">
          <div className="px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 border-b border-zinc-800 bg-[#0E0E12]">
            <div className="flex items-center gap-2">
              <div className="inline-flex rounded bg-zinc-900 border border-zinc-800 p-0.5 text-xs font-semibold shrink-0">
                <button
                  type="button"
                  onClick={() => setPickerMode('map')}
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded transition-colors ${
                    pickerMode === 'map' ? 'bg-zinc-100 text-zinc-950' : 'text-zinc-400 hover:text-white'
                  }`}
                >
                  <MapIcon className="w-3.5 h-3.5" />
                  <span>{t('seatMap')}</span>
                </button>
                <button
                  type="button"
                  onClick={() => setPickerMode('list')}
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded transition-colors ${
                    pickerMode === 'list' ? 'bg-zinc-100 text-zinc-950' : 'text-zinc-400 hover:text-white'
                  }`}
                >
                  <List className="w-3.5 h-3.5" />
                  <span>{t('bySection')}</span>
                </button>
              </div>

              {pickerMode === 'map' && (
                <button
                  type="button"
                  onClick={() => setIs3D((v) => !v)}
                  className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded border text-xs font-semibold transition-colors ${
                    is3D
                      ? 'bg-[#FF2E54] text-white border-[#FF2E54]'
                      : 'bg-zinc-900 text-zinc-300 border-zinc-800 hover:border-zinc-600'
                  }`}
                  title="Toggle 3D Isometric Arena View"
                >
                  <Box className="w-3.5 h-3.5" />
                  <span>{is3D ? t('view3dOn') : t('view3d')}</span>
                </button>
              )}
            </div>

            {pickerMode === 'map' && (
              <div className="flex flex-wrap items-center gap-1.5">
                <button
                  onClick={() => focusTierOnMap('ALL')}
                  className={`px-2.5 py-1 rounded text-xs font-semibold transition-colors ${
                    activeTierFilter === 'ALL' ? 'bg-white text-zinc-950' : 'text-zinc-400 hover:text-white hover:bg-zinc-800'
                  }`}
                >
                  {t('all')}
                </button>
                {tiers.map((tier) => (
                  <button
                    key={tier.tier_code}
                    onClick={() => focusTierOnMap(tier.tier_code)}
                    className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded text-xs font-medium transition-colors ${
                      activeTierFilter === tier.tier_code
                        ? 'bg-zinc-800 text-white ring-1 ring-zinc-500'
                        : 'text-zinc-300 hover:bg-zinc-800/80'
                    }`}
                  >
                    <span className="w-2 h-2 rounded-full shrink-0" style={{ backgroundColor: tier.color_hex }} />
                    <span>{tierShortLabel(tier)}</span>
                    <span className="text-zinc-500 tabular-nums">{tier.available}</span>
                  </button>
                ))}
                {resaleSeatsOnMap.length > 0 && (
                  <button
                    onClick={() => focusTierOnMap('RESALE')}
                    className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded text-xs font-semibold transition-colors ${
                      activeTierFilter === 'RESALE'
                        ? 'bg-purple-600 text-white'
                        : 'text-purple-300 hover:bg-purple-950/60'
                    }`}
                  >
                    <span className="w-2 h-2 rounded-full bg-purple-400 shrink-0" />
                    <span>{t('resale')}</span>
                    <span className="opacity-80 tabular-nums">{resaleSeatsOnMap.length}</span>
                  </button>
                )}
              </div>
            )}
          </div>

          {pickerMode === 'map' ? (
            <div className="bg-[#0A0A0D] select-none">
              {/* Top Live HUD + Real-Time WebSocket Presence */}
              <div className="px-4 py-2.5 border-b border-zinc-800/70 flex flex-wrap items-center justify-between gap-2 text-xs min-h-[42px] bg-[#0E0E12]">
                {hoveredSeat ? (
                  <div className="inline-flex items-center gap-2.5 text-white font-medium tabular-nums">
                    <span
                      className="w-2.5 h-2.5 rounded-full shrink-0"
                      style={{ backgroundColor: hoveredSeat.resale_listing_id ? '#A855F7' : hoveredSeat.color_hex }}
                    />
                    <span className="font-semibold">{hoveredSeat.section_name}</span>
                    <span className="text-zinc-400">
                      Row {hoveredSeat.row_label}, Seat {hoveredSeat.seat_number}
                    </span>
                    {hoveredSeat.resale_listing_id ? (
                      <span className="text-purple-300 font-bold">
                        Resale {formatUZS(hoveredSeat.resale_price || 0)}
                      </span>
                    ) : hoveredSeat.hold_status === 'OTHER' ? (
                      <span className="text-amber-400 font-semibold">Held by another buyer</span>
                    ) : (
                      <span className={hoveredSeat.seat_status === 'SOLD' ? 'text-zinc-500 font-semibold' : 'text-emerald-400 font-bold'}>
                        {hoveredSeat.seat_status === 'SOLD' ? 'Sold' : formatUZS(hoveredSeat.seat_price)}
                      </span>
                    )}
                  </div>
                ) : (
                  <span className="text-zinc-500">
                    {resaleSeatsOnMap.length > 0
                      ? `${resaleSeatsOnMap.length} purple Verified Resale seat available on map. Click a section to zoom.`
                      : 'Click any section above to zoom in, or click seats directly.'}
                  </span>
                )}

                <div className="flex items-center gap-3 shrink-0 text-[11px] font-mono">
                  <span className="inline-flex items-center gap-1.5 text-emerald-400">
                    <span className={`w-2 h-2 rounded-full ${wsLive ? 'bg-emerald-400 animate-pulse' : 'bg-zinc-600'}`} />
                    <span>{wsLive ? `Live (${activeViewers})` : 'Sync'}</span>
                  </span>
                  <span className="text-zinc-500 tabular-nums">{Math.round(zoom * 100)}%</span>
                </div>
              </div>

              {/* Dedicated Overflow-Hidden Interactive 2D/3D SVG Viewport */}
              <div
                ref={canvasRef}
                className={`relative w-full overflow-hidden ${
                  dragging ? 'cursor-grabbing' : zoom > 1 ? 'cursor-grab' : ''
                }`}
                onMouseDown={(e) => {
                  if ((e.target as HTMLElement).closest('[data-seat]')) return;
                  setDragging({ startX: e.clientX, startY: e.clientY, origX: pan.x, origY: pan.y });
                }}
                onMouseMove={(e) => {
                  if (!dragging) return;
                  const dx = e.clientX - dragging.startX;
                  const dy = e.clientY - dragging.startY;
                  setPan({
                    x: Math.max(-280, Math.min(280, dragging.origX + dx)),
                    y: Math.max(-220, Math.min(220, dragging.origY + dy)),
                  });
                }}
                onMouseUp={() => setDragging(null)}
                onMouseLeave={() => setDragging(null)}
              >
                <svg
                  viewBox={`0 0 1000 ${svgHeight}`}
                  className="w-full h-auto block transition-transform duration-300 ease-out"
                  style={{
                    transform: is3D
                      ? `perspective(1000px) rotateX(28deg) translate(${pan.x}px, ${pan.y}px) scale(${zoom * 0.96})`
                      : `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
                    transformOrigin: '50% 48%',
                  }}
                >
                  <defs>
                    <linearGradient id="pitchGreen" x1="0" y1="0" x2="1" y2="0">
                      <stop offset="0%" stopColor="#065F46" />
                      <stop offset="50%" stopColor="#047857" />
                      <stop offset="100%" stopColor="#065F46" />
                    </linearGradient>
                  </defs>

                  {vtype === 'STADIUM' && (
                    <g>
                      <rect x="125" y="42" width="750" height="450" rx="54" fill="#121216" stroke="#27272A" strokeWidth="1.5" />
                      <rect x="265" y="160" width="470" height="210" rx="6" fill="url(#pitchGreen)" stroke="#34D399" strokeWidth="1.4" strokeOpacity="0.6" />
                      {[0, 1, 2, 3, 4, 5, 6, 7].map((i) => (
                        <rect key={i} x={265 + i * 58.75} y={160} width={29.4} height={210} fill="#10B981" fillOpacity={0.07} />
                      ))}
                      <line x1="500" y1="160" x2="500" y2="370" stroke="#ECFDF5" strokeOpacity="0.55" strokeWidth="1.2" />
                      <circle cx="500" cy="265" r="34" fill="none" stroke="#ECFDF5" strokeOpacity="0.55" strokeWidth="1.2" />
                      <rect x="265" y="210" width="56" height="110" fill="none" stroke="#ECFDF5" strokeOpacity="0.55" strokeWidth="1.2" />
                      <rect x="679" y="210" width="56" height="110" fill="none" stroke="#ECFDF5" strokeOpacity="0.55" strokeWidth="1.2" />
                      <text x="500" y="269" textAnchor="middle" fill="#ECFDF5" fillOpacity="0.35" fontSize="13" fontWeight="700" letterSpacing="3">
                        MILLIY PITCH
                      </text>
                      <text x="500" y="56" textAnchor="middle" fill="#FBBF24" fontSize="11" fontWeight="700" letterSpacing="1.2">
                        WEST VIP TRIBUNE ({vipTier ? formatUZS(vipTier.seat_price) : ''})
                      </text>
                      <text x="500" y="484" textAnchor="middle" fill="#34D399" fontSize="11" fontWeight="700" letterSpacing="1.2">
                        EAST SIDELINE STAND ({lowerTier ? formatUZS(lowerTier.seat_price) : ''})
                      </text>
                      <text x="112" y="268" textAnchor="middle" fill="#38BDF8" fontSize="10" fontWeight="700" transform="rotate(-90 112 268)">
                        NORTH STAND
                      </text>
                      <text x="888" y="268" textAnchor="middle" fill="#38BDF8" fontSize="10" fontWeight="700" transform="rotate(90 888 268)">
                        SOUTH STAND
                      </text>
                    </g>
                  )}

                  {vtype === 'THEATER' && (
                    <g>
                      <path d="M 270 0 L 730 0 L 730 56 Q 500 80 270 56 Z" fill="#18181D" stroke="#3F3F46" strokeWidth="1.4" />
                      <text x="500" y="40" textAnchor="middle" fill="#FAFAFA" fontSize="14" fontWeight="700" letterSpacing="2">
                        STAGE
                      </text>
                      <path d="M 340 80 Q 500 120 660 80 Q 500 98 340 80 Z" fill="#27201A" stroke="#78350F" strokeWidth="1.2" />
                      <text x="500" y="95" textAnchor="middle" fill="#FDE68A" fontSize="9.5" fontWeight="700" letterSpacing="1.5">
                        ORCHESTRA PIT
                      </text>
                      <rect x="96" y="150" width="72" height="198" rx="8" fill="#141419" stroke="#3F3F46" strokeWidth="1.2" />
                      <text x="132" y="142" textAnchor="middle" fill="#FBBF24" fontSize="9.5" fontWeight="700">
                        ROYAL BOX L
                      </text>
                      <rect x="832" y="150" width="72" height="198" rx="8" fill="#141419" stroke="#3F3F46" strokeWidth="1.2" />
                      <text x="868" y="142" textAnchor="middle" fill="#FBBF24" fontSize="9.5" fontWeight="700">
                        ROYAL BOX R
                      </text>
                      <rect x="493" y="220" width="14" height="106" rx="3" fill="#27272A" />
                      <text x="500" y="142" textAnchor="middle" fill="#A1A1AA" fontSize="10.5" fontWeight="600">
                        FRONT ORCHESTRA VIP ({vipTier ? formatUZS(vipTier.seat_price) : ''})
                      </text>
                      <text x="500" y="215" textAnchor="middle" fill="#A1A1AA" fontSize="10.5" fontWeight="600">
                        MAIN PARTERRE ({lowerTier ? formatUZS(lowerTier.seat_price) : ''})
                      </text>
                      <text x="500" y="362" textAnchor="middle" fill="#A1A1AA" fontSize="10.5" fontWeight="600">
                        DRESS CIRCLE ({balconyTier ? formatUZS(balconyTier.seat_price) : ''})
                      </text>
                    </g>
                  )}

                  {vtype !== 'STADIUM' && vtype !== 'THEATER' && (
                    <g>
                      <path d="M 320 0 L 680 0 L 680 54 Q 500 88 320 54 Z" fill="#18181D" stroke="#3F3F46" strokeWidth="1.5" />
                      <text x="500" y="42" textAnchor="middle" fill="#FAFAFA" fontSize="15" fontWeight="700" letterSpacing="2.5">
                        STAGE
                      </text>
                      {vipTier && (
                        <text x="500" y="130" textAnchor="middle" fill="#A1A1AA" fontSize="11" fontWeight="600">
                          {vipTier.section_name.toUpperCase()} ({formatUZS(vipTier.seat_price)})
                        </text>
                      )}
                      {lowerTier && (
                        <text x="500" y="228" textAnchor="middle" fill="#A1A1AA" fontSize="11" fontWeight="600">
                          {lowerTier.section_name.toUpperCase()} ({formatUZS(lowerTier.seat_price)})
                        </text>
                      )}
                      {balconyTier && (
                        <text x="500" y="348" textAnchor="middle" fill="#A1A1AA" fontSize="11" fontWeight="600">
                          {balconyTier.section_name.toUpperCase()} ({formatUZS(balconyTier.seat_price)})
                        </text>
                      )}
                      <path d="M 275 186 Q 500 245 725 186" fill="none" stroke="#27272A" strokeWidth="1" strokeDasharray="4 4" />
                      <path d="M 188 292 Q 500 374 812 292" fill="none" stroke="#27272A" strokeWidth="1" strokeDasharray="4 4" />
                    </g>
                  )}

                  {rowLabels.map((rl, idx) => (
                    <text
                      key={`${rl.label}-${idx}`}
                      x={rl.x}
                      y={rl.y}
                      textAnchor="middle"
                      fill="#71717A"
                      fontSize="10"
                      fontWeight="700"
                      fontFamily="JetBrains Mono, monospace"
                    >
                      {rl.label}
                    </text>
                  ))}

                  {seats.map((seat) => {
                    const isSelected = selectedIds.includes(seat.seat_id);
                    const isResale = Boolean(seat.resale_listing_id);
                    const isResaleSelected = activeResaleSeat?.seat_id === seat.seat_id;
                    const isHeldOther = seat.hold_status === 'OTHER';
                    const isSold = seat.seat_status === 'SOLD' && !isResale;
                    const isHovered = hoveredSeat?.seat_id === seat.seat_id;
                    const dimmedByFilter =
                      activeTierFilter === 'RESALE'
                        ? !isResale
                        : activeTierFilter !== 'ALL' && seat.tier_code !== activeTierFilter && !isSelected && !isResaleSelected;

                    const fill = isResale
                      ? '#A855F7'
                      : isHeldOther
                      ? '#D97706'
                      : isSold
                      ? '#27272A'
                      : isSelected
                      ? '#FF2E54'
                      : seat.color_hex;
                    const radius = isSelected || isResaleSelected ? 8.5 : isHovered && !isSold ? 8.2 : isResale ? 7.6 : 6.8;

                    return (
                      <g
                        key={seat.seat_id}
                        data-seat="true"
                        onClick={() => toggleSeat(seat)}
                        onMouseEnter={() => setHoveredSeat(seat)}
                        onMouseLeave={() => setHoveredSeat(null)}
                        style={{ cursor: isSold || isHeldOther ? 'not-allowed' : 'pointer' }}
                        opacity={dimmedByFilter ? 0.14 : isSold ? 0.42 : 1}
                      >
                        {/* Invisible generous click hitbox so seats click effortlessly in 2D & 3D */}
                        {!isSold && !isHeldOther && (
                          <circle cx={seat.x_pos} cy={seat.y_pos} r={11} fill="transparent" />
                        )}
                        {isResale && (
                          <circle cx={seat.x_pos} cy={seat.y_pos} r={10.5} fill="#A855F7" fillOpacity={0.22} />
                        )}
                        <circle
                          cx={seat.x_pos}
                          cy={seat.y_pos}
                          r={radius}
                          fill={fill}
                          stroke={isSelected || isResaleSelected || (isHovered && !isSold) ? '#FFFFFF' : '#09090B'}
                          strokeWidth={isSelected || isResaleSelected ? 2 : 1.2}
                        />
                        {((!isSold && !isHeldOther && (showSeatNums || isSelected || isHovered)) || isResale) && (
                          <text
                            x={seat.x_pos}
                            y={seat.y_pos + 2.8}
                            textAnchor="middle"
                            fill={isSelected || isResale ? '#FFFFFF' : '#09090B'}
                            fontSize="7.2"
                            fontWeight="800"
                            pointerEvents="none"
                          >
                            {isResale ? 'R' : seat.seat_number}
                          </text>
                        )}
                      </g>
                    );
                  })}
                </svg>
              </div>

              {/* Bottom Zoom + Color Legend (includes Resale & Held states!) */}
              <div className="px-3.5 py-2.5 border-t border-zinc-800/90 bg-[#0E0E12] flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-1">
                  <button
                    onClick={() => setZoom((z) => Math.min(2.0, Number((z + 0.2).toFixed(2))))}
                    className="w-7 h-7 rounded bg-zinc-900 border border-zinc-800 text-zinc-200 hover:bg-zinc-800 flex items-center justify-center"
                    aria-label="Zoom in"
                  >
                    <Plus className="w-3.5 h-3.5" />
                  </button>
                  <button
                    onClick={() => setZoom((z) => Math.max(0.9, Number((z - 0.2).toFixed(2))))}
                    className="w-7 h-7 rounded bg-zinc-900 border border-zinc-800 text-zinc-200 hover:bg-zinc-800 flex items-center justify-center"
                    aria-label="Zoom out"
                  >
                    <Minus className="w-3.5 h-3.5" />
                  </button>
                  <button
                    onClick={() => {
                      setActiveTierFilter('ALL');
                      setZoom(1);
                      setPan({ x: 0, y: 0 });
                    }}
                    className="px-2.5 h-7 rounded bg-zinc-900 border border-zinc-800 text-zinc-300 hover:bg-zinc-800 text-[11px] font-medium inline-flex items-center gap-1"
                  >
                    <RotateCcw className="w-3 h-3" />
                    <span>Reset</span>
                  </button>
                </div>

                <div className="flex flex-wrap items-center gap-x-3.5 gap-y-1 text-[11px] text-zinc-400">
                  {tiers.map((t) => (
                    <span key={t.tier_code} className="inline-flex items-center gap-1.5">
                      <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: t.color_hex }} />
                      <span>{t.section_name}</span>
                    </span>
                  ))}
                  <span className="inline-flex items-center gap-1.5 text-purple-300">
                    <span className="w-2.5 h-2.5 rounded-full bg-purple-500" />
                    <span>Resale</span>
                  </span>
                  <span className="inline-flex items-center gap-1.5 text-amber-400">
                    <span className="w-2.5 h-2.5 rounded-full bg-amber-600" />
                    <span>Held</span>
                  </span>
                  <span className="inline-flex items-center gap-1.5 text-white">
                    <span className="w-2.5 h-2.5 rounded-full bg-[#FF2E54] ring-1 ring-white" />
                    <span>Selected</span>
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="w-2.5 h-2.5 rounded-full bg-zinc-700" />
                    <span>Sold</span>
                  </span>
                </div>
              </div>
            </div>
          ) : (
            /* MODE 2: BY SECTION & ROW PICKER */
            <div className="p-4 divide-y divide-zinc-800/90 max-h-[560px] overflow-y-auto">
              {tiers.map((t) => {
                const isOpen = expandedTier === t.tier_code;
                const rows = seatsByTierAndRow.get(t.tier_code) || [];
                return (
                  <div key={t.tier_code} className="py-3 first:pt-0 last:pb-0">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <button
                        type="button"
                        onClick={() => setExpandedTier(isOpen ? '' : t.tier_code)}
                        className="flex items-center gap-3 text-left flex-1 min-w-0"
                      >
                        <span className="w-3 h-3 rounded-full shrink-0" style={{ backgroundColor: t.color_hex }} />
                        <div className="min-w-0">
                          <div className="font-display font-bold text-sm text-white truncate">{t.section_name}</div>
                          <div className="text-xs text-zinc-400 tabular-nums">
                            {formatUZS(t.seat_price)} per seat — {t.available} available
                          </div>
                        </div>
                      </button>
                      <div className="flex items-center gap-2 shrink-0">
                        <button
                          type="button"
                          onClick={() => pickBestAdjacent(ticketQty, t.tier_code)}
                          disabled={t.available === 0}
                          className="px-3 py-1.5 rounded bg-white hover:bg-zinc-200 disabled:opacity-40 text-zinc-950 text-xs font-semibold"
                        >
                          Pick {ticketQty} Best
                        </button>
                        <button
                          type="button"
                          onClick={() => setExpandedTier(isOpen ? '' : t.tier_code)}
                          className="p-1.5 rounded border border-zinc-800 text-zinc-400 hover:text-white"
                          aria-label="Toggle rows"
                        >
                          <ChevronDown className={`w-4 h-4 transition-transform ${isOpen ? 'rotate-180' : ''}`} />
                        </button>
                      </div>
                    </div>

                    {isOpen && (
                      <div className="mt-3 space-y-2.5 pl-6">
                        {rows.map((r) => (
                          <div key={r.row} className="p-2.5 rounded bg-zinc-900/70 border border-zinc-800/80">
                            <div className="flex items-center justify-between gap-2 mb-2">
                              <span className="text-xs font-semibold text-zinc-200 font-mono">
                                Row {r.row}
                                <span className="ml-2 text-zinc-500 font-sans font-normal">{r.availableCount} open</span>
                              </span>
                              {r.availableCount >= ticketQty && (
                                <button
                                  type="button"
                                  onClick={() => pickBestAdjacent(ticketQty, t.tier_code, r.row)}
                                  className="text-[11px] font-semibold text-[#FF2E54] hover:underline"
                                >
                                  Select {ticketQty} in Row {r.row}
                                </button>
                              )}
                            </div>
                            <div className="flex flex-wrap gap-1.5">
                              {r.seats.map((seat) => {
                                const isSel = selectedIds.includes(seat.seat_id);
                                const isResale = Boolean(seat.resale_listing_id);
                                const isHeldOther = seat.hold_status === 'OTHER';
                                const isSold = seat.seat_status === 'SOLD' && !isResale;
                                return (
                                  <button
                                    key={seat.seat_id}
                                    type="button"
                                    disabled={isSold || isHeldOther}
                                    onClick={() => toggleSeat(seat)}
                                    className={`w-8 h-8 rounded text-[11px] font-mono font-bold transition-colors ${
                                      isResale
                                        ? 'bg-purple-600 hover:bg-purple-500 text-white border border-purple-400'
                                        : isHeldOther
                                        ? 'bg-amber-950/60 text-amber-500 border border-amber-800/60 cursor-not-allowed'
                                        : isSold
                                        ? 'bg-zinc-950 text-zinc-700 border border-zinc-800/50 cursor-not-allowed line-through'
                                        : isSel
                                        ? 'bg-[#FF2E54] text-white border border-white'
                                        : 'bg-zinc-800 hover:bg-zinc-700 text-zinc-100 border border-zinc-700'
                                    }`}
                                    title={isResale ? `Verified Resale: ${formatUZS(seat.resale_price || 0)}` : undefined}
                                  >
                                    {seat.seat_number}
                                  </button>
                                );
                              })}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* RIGHT: Ticketmaster Pro Order Drawer (With Live Hold Timer, Resale Swap, Split-Bill & Loyalty Points) */}
        <aside className="bg-[#121216] rounded-lg border border-zinc-800 p-5 lg:sticky lg:top-20">
          {/* Active 5-Minute Concurrency Hold Countdown */}
          {holdSecondsLeft > 0 && selectedSeats.length > 0 && (
            <div className="mb-3.5 px-3 py-2 rounded bg-amber-950/40 border border-amber-800/70 flex items-center justify-between text-xs">
              <span className="inline-flex items-center gap-1.5 text-amber-300 font-medium">
                <Clock className="w-3.5 h-3.5" />
                {t('seatsHeldForYou')}
              </span>
              <span className="font-mono font-bold text-amber-200 tabular-nums">{formatTimer(holdSecondsLeft)}</span>
            </div>
          )}

          {/* SPECIAL MODE: VERIFIED P2P RESALE SEAT SELECTED */}
          {activeResaleSeat ? (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <span className="inline-flex items-center gap-1.5 text-xs font-bold text-purple-300">
                  <Repeat className="w-4 h-4" />
                  Verified Fan Resale
                </span>
                <button
                  onClick={() => setActiveResaleSeat(null)}
                  className="text-xs text-zinc-500 hover:text-white"
                >
                  Cancel
                </button>
              </div>
              <div className="p-3.5 rounded bg-purple-950/30 border border-purple-500/40 text-xs space-y-1">
                <div className="font-bold text-sm text-white">
                  {activeResaleSeat.section_name} — Row {activeResaleSeat.row_label} #{activeResaleSeat.seat_number}
                </div>
                <div className="text-zinc-400">Seller: {activeResaleSeat.resale_seller}</div>
                <div className="text-zinc-400">
                  Original face value: {formatUZS(activeResaleSeat.resale_original_price || activeResaleSeat.seat_price)}
                </div>
                <div className="pt-2 text-emerald-300">
                  Guaranteed authentic — new QR code issued instantly, seller's old QR voided.
                </div>
              </div>
              <div className="flex items-baseline justify-between pt-2 border-t border-zinc-800">
                <span className="font-display font-bold text-sm text-white">Resale Total</span>
                <span className="font-display font-extrabold text-xl text-white tabular-nums">
                  {formatUZS(activeResaleSeat.resale_price || 0)}
                </span>
              </div>
              <button
                onClick={handleBuyActiveResale}
                disabled={submitting || user?.user_id === activeResaleSeat.resale_seller_id}
                className="w-full py-3 rounded-md bg-purple-600 hover:bg-purple-500 disabled:bg-zinc-800 disabled:text-zinc-500 text-white font-bold text-sm"
              >
                {user?.user_id === activeResaleSeat.resale_seller_id
                  ? 'Your Active Listing'
                  : submitting
                  ? 'Swapping Ownership...'
                  : `Buy Resale · ${formatUZS(activeResaleSeat.resale_price || 0)}`}
              </button>
              {checkoutError && (
                <div className="p-3 rounded bg-rose-950/60 border border-rose-800 text-xs text-rose-200 flex items-start gap-2">
                  <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-[#FF2E54]" />
                  <span>{checkoutError}</span>
                </div>
              )}
            </div>
          ) : (
            <>
              {/* Quick Ticket Count + 1-Click Best Seats Finder */}
              <div className="flex items-center justify-between gap-2 pb-4 mb-4 border-b border-zinc-800">
                <div>
                  <div className="text-xs text-zinc-400">{t('ticketsLabel')}</div>
                  <div className="inline-flex items-center gap-2 mt-1">
                    <button
                      type="button"
                      onClick={() => setTicketQty((q) => Math.max(1, q - 1))}
                      className="w-7 h-7 rounded border border-zinc-700 bg-zinc-900 hover:bg-zinc-800 text-white flex items-center justify-center"
                      aria-label="Decrease tickets"
                    >
                      <Minus className="w-3.5 h-3.5" />
                    </button>
                    <span className="w-5 text-center font-bold text-sm text-white tabular-nums">{ticketQty}</span>
                    <button
                      type="button"
                      onClick={() => setTicketQty((q) => Math.min(6, q + 1))}
                      className="w-7 h-7 rounded border border-zinc-700 bg-zinc-900 hover:bg-zinc-800 text-white flex items-center justify-center"
                      aria-label="Increase tickets"
                    >
                      <Plus className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>

                <button
                  type="button"
                  onClick={() => pickBestAdjacent(ticketQty)}
                  className="px-4 py-2 rounded-md bg-white hover:bg-zinc-200 text-zinc-950 text-xs font-bold transition-colors"
                >
                  {t('findBest')} {ticketQty}
                </button>
              </div>

              {/* Selected Seats List */}
              <div className="flex items-center justify-between mb-2">
                <h2 className="font-display font-bold text-sm text-white">
                  {t('selectedSeats')} ({selectedSeats.length})
                </h2>
                {selectedSeats.length > 0 && (
                  <button
                    onClick={() => {
                      setSelectedIds([]);
                      setSplitMode(false);
                    }}
                    className="text-xs text-zinc-500 hover:text-zinc-200"
                  >
                    {t('clear')}
                  </button>
                )}
              </div>

              {selectedSeats.length === 0 ? (
                <div className="rounded border border-dashed border-zinc-800 bg-zinc-950/60 p-4 text-center mb-4">
                  <p className="text-xs text-zinc-400">
                    Click seats on the map, use <strong className="text-zinc-200">By Section</strong>, or press{' '}
                    <strong className="text-zinc-200">Find Best {ticketQty}</strong>.
                  </p>
                </div>
              ) : (
                <div className="space-y-1.5 mb-3.5 max-h-40 overflow-y-auto pr-1">
                  {selectedSeats.map((s, idx) => (
                    <div key={s.seat_id} className="px-3 py-2 rounded bg-zinc-900 border border-zinc-800 text-xs space-y-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2 min-w-0">
                          <span className="w-2 h-2 rounded-full shrink-0" style={{ backgroundColor: s.color_hex }} />
                          <span className="font-medium text-zinc-100 truncate">
                            {s.section_name}, Row {s.row_label} #{s.seat_number}
                          </span>
                        </div>
                        <div className="flex items-center gap-2 shrink-0">
                          <span className="font-semibold text-white tabular-nums">{formatUZS(s.seat_price)}</span>
                          <button
                            onClick={() => toggleSeat(s)}
                            className="text-zinc-500 hover:text-[#FF2E54]"
                            aria-label="Remove seat"
                          >
                            <X className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>

                      {/* Friend Assignment Dropdown when Split-Bill Mode is ON */}
                      {splitMode && (
                        <div className="flex items-center justify-between gap-2 pt-1 border-t border-zinc-800/80 text-[11px]">
                          <span className="text-zinc-500">Paid by:</span>
                          {idx === 0 ? (
                            <span className="font-semibold text-emerald-400">You (pays now)</span>
                          ) : (
                            <select
                              value={splitAssignees[s.seat_id] || 'malika'}
                              onChange={(e) => setSplitAssignees({ ...splitAssignees, [s.seat_id]: e.target.value })}
                              className="bg-zinc-950 border border-zinc-700 rounded px-2 py-0.5 text-[11px] text-white"
                            >
                              {friendsDir.map((f) => (
                                <option key={f.username} value={f.username}>
                                  {f.full_name} (@{f.username})
                                </option>
                              ))}
                            </select>
                          )}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}

              {/* Group Split-Bill Toggle (Visible when 2+ seats selected!) */}
              {selectedSeats.length >= 2 && user && (
                <button
                  type="button"
                  onClick={() => setSplitMode((v) => !v)}
                  className={`w-full mb-3.5 px-3 py-2 rounded border text-xs font-semibold flex items-center justify-between transition-colors ${
                    splitMode
                      ? 'bg-sky-950/50 border-sky-600 text-sky-200'
                      : 'bg-zinc-900 border-zinc-800 hover:border-zinc-600 text-zinc-300'
                  }`}
                >
                  <span className="inline-flex items-center gap-2">
                    <Users className="w-3.5 h-3.5 text-sky-400" />
                    <span>{t('splitBillWithFriends')}</span>
                  </span>
                  <span className="text-[11px]">{splitMode ? 'ON' : 'OFF'}</span>
                </button>
              )}

              {/* Promo Code + Loyalty Points Redemption */}
              {!splitMode && (
                <>
                  <div className="mb-3">
                    {appliedPromo ? (
                      <div className="flex items-center justify-between px-3 py-2 rounded bg-emerald-950/50 border border-emerald-800 text-xs">
                        <span className="font-semibold text-emerald-300">
                          <code className="font-mono">{appliedPromo.code}</code> (-{appliedPromo.discount_pct}%)
                        </span>
                        <button
                          type="button"
                          onClick={() => {
                            setAppliedPromo(null);
                            setPromoInput('');
                            setPromoMsg(null);
                          }}
                          className="text-emerald-300 hover:text-white inline-flex items-center gap-0.5"
                        >
                          <X className="w-3.5 h-3.5" />
                          Remove
                        </button>
                      </div>
                    ) : (
                      <>
                        <div className="flex gap-2">
                          <input
                            type="text"
                            value={promoInput}
                            onChange={(e) => setPromoInput(e.target.value.toUpperCase())}
                            onKeyDown={(e) => {
                              if (e.key === 'Enter') {
                                e.preventDefault();
                                handleApplyPromo();
                              }
                            }}
                            placeholder={t('promoPlaceholder')}
                            className="flex-1 h-9 px-3 rounded bg-zinc-900 border border-zinc-800 text-xs text-white placeholder:text-zinc-500 focus:border-zinc-500 focus:outline-none uppercase font-mono"
                          />
                          <button
                            type="button"
                            onClick={handleApplyPromo}
                            className="px-3.5 h-9 rounded border border-zinc-700 bg-zinc-900 hover:bg-zinc-800 text-xs font-semibold text-white"
                          >
                            {t('apply')}
                          </button>
                        </div>
                        {promoMsg && promoMsg.type === 'err' && (
                          <p className="text-xs mt-1.5 text-[#FF2E54]">{promoMsg.text}</p>
                        )}
                      </>
                    )}
                  </div>

                  {/* Redeem Loyalty Points Toggle */}
                  {user && maxRedeemableUzs > 0 && selectedSeats.length > 0 && (
                    <button
                      type="button"
                      onClick={() => setRedeemPoints((v) => !v)}
                      className={`w-full mb-3 px-3 py-2 rounded border text-xs flex items-center justify-between transition-colors ${
                        redeemPoints
                          ? 'bg-amber-950/40 border-amber-600/70 text-amber-200'
                          : 'bg-zinc-900 border-zinc-800 hover:border-zinc-600 text-zinc-300'
                      }`}
                    >
                      <span className="inline-flex items-center gap-1.5 font-medium">
                        <Award className="w-3.5 h-3.5 text-amber-400" />
                        Redeem {Math.floor((user.loyalty_points || 0) / 100) * 100} pts (-{formatUZS(maxRedeemableUzs)})
                      </span>
                      <span className="font-bold text-[11px]">{redeemPoints ? 'APPLIED' : 'USE'}</span>
                    </button>
                  )}

                  {/* Collapsible Venue Extras */}
                  {addons.length > 0 && (
                    <div className="mb-3 border-t border-zinc-800 pt-2.5">
                      <button
                        type="button"
                        onClick={() => setAddonsOpen((v) => !v)}
                        className="w-full flex items-center justify-between text-xs font-semibold text-zinc-300 hover:text-white"
                      >
                        <span>
                          {t('venueExtras')} {selectedAddons.length > 0 ? `(${selectedAddons.length} ${t('added')})` : `(${t('optional')})`}
                        </span>
                        <ChevronDown className={`w-4 h-4 text-zinc-500 transition-transform ${addonsOpen ? 'rotate-180' : ''}`} />
                      </button>

                      {addonsOpen && (
                        <div className="mt-2 grid grid-cols-1 gap-1.5">
                          {addons.map((a) => {
                            const active = selectedAddonIds.includes(a.addon_id);
                            const Icon =
                              a.category === 'PARKING'
                                ? Car
                                : a.category === 'ENTRY'
                                ? Zap
                                : a.category === 'MERCH'
                                ? BookOpen
                                : Coffee;
                            return (
                              <button
                                key={a.addon_id}
                                type="button"
                                onClick={() => toggleAddon(a.addon_id)}
                                className={`w-full text-left px-2.5 py-2 rounded border transition-colors flex items-center justify-between gap-2 ${
                                  active
                                    ? 'bg-[#FF2E54]/15 border-[#FF2E54] text-white'
                                    : 'bg-zinc-900 border-zinc-800 hover:border-zinc-600 text-zinc-300'
                                }`}
                              >
                                <div className="flex items-center gap-2 min-w-0">
                                  <span className={`w-5 h-5 rounded flex items-center justify-center shrink-0 ${active ? 'bg-[#FF2E54] text-white' : 'bg-zinc-800 text-zinc-400'}`}>
                                    {active ? <Check className="w-3 h-3" /> : <Icon className="w-3 h-3" />}
                                  </span>
                                  <span className="text-xs font-medium truncate">{a.name}</span>
                                </div>
                                <span className="text-xs font-semibold text-zinc-200 tabular-nums shrink-0">
                                  +{formatUZS(a.price)}
                                </span>
                              </button>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Payment Method */}
                  <div className="mb-3 border-t border-zinc-800 pt-2.5">
                    <div className="text-xs text-zinc-400 mb-1.5">{t('payWith')}</div>
                    <div className="grid grid-cols-4 gap-1.5">
                      {(['WALLET', 'HUMO', 'UZCARD', 'CLICK'] as const).map((m) => (
                        <button
                          key={m}
                          type="button"
                          onClick={() => {
                            setPayMethod(m);
                            if (m === 'HUMO') setCardLast4('9860 0401 •••• 4821');
                            if (m === 'UZCARD') setCardLast4('8600 1404 •••• 7712');
                          }}
                          className={`py-1.5 rounded border text-[11px] font-semibold transition-colors ${
                            payMethod === m
                              ? 'bg-zinc-100 text-zinc-950 border-white'
                              : 'bg-zinc-900 text-zinc-400 border-zinc-800 hover:border-zinc-600'
                          }`}
                        >
                          {m === 'WALLET' ? t('wallet') : m}
                        </button>
                      ))}
                    </div>
                    {(payMethod === 'HUMO' || payMethod === 'UZCARD') && (
                      <div className="mt-2 p-2.5 rounded bg-zinc-950 border border-zinc-800 flex items-center justify-between gap-2 text-[11px]">
                        <input
                          type="text"
                          value={cardLast4}
                          onChange={(e) => setCardLast4(e.target.value)}
                          aria-label="Card number"
                          className="bg-transparent font-mono text-zinc-200 focus:outline-none w-full"
                        />
                        <span className="text-zinc-500 font-mono shrink-0">08/28</span>
                      </div>
                    )}
                    {payMethod === 'CLICK' && (
                      <div className="mt-2 p-2.5 rounded bg-zinc-950 border border-zinc-800 flex items-center justify-between gap-2 text-[11px]">
                        <input
                          type="text"
                          value={clickPhone}
                          onChange={(e) => setClickPhone(e.target.value)}
                          aria-label="Click phone"
                          className="bg-transparent font-mono text-zinc-200 focus:outline-none w-full"
                        />
                        <span className="text-sky-400 font-semibold shrink-0">Click Up</span>
                      </div>
                    )}
                  </div>
                </>
              )}

              {/* Totals */}
              <div className="border-t border-zinc-800 pt-3 space-y-1.5 text-xs mb-3.5 tabular-nums">
                {splitMode && selectedSeats.length >= 2 ? (
                  <>
                    <div className="flex justify-between text-zinc-400">
                      <span>Your seat share (now)</span>
                      <span className="text-emerald-400 font-bold">
                        {formatUZS((selectedSeats[0]?.seat_price || 0) + event.service_fee)}
                      </span>
                    </div>
                    <div className="flex justify-between text-zinc-400">
                      <span>Friends pay via 🔔 invite</span>
                      <span className="text-zinc-200 font-medium">
                        {formatUZS(subtotal - (selectedSeats[0]?.seat_price || 0) + event.service_fee * (selectedSeats.length - 1))}
                      </span>
                    </div>
                  </>
                ) : (
                  <>
                    <div className="flex justify-between text-zinc-400">
                      <span>{t('seatsLabel')}</span>
                      <span className="text-zinc-200 font-medium">{formatUZS(subtotal)}</span>
                    </div>
                    {addonsTotal > 0 && (
                      <div className="flex justify-between text-zinc-400">
                        <span>Extras ({selectedAddons.length})</span>
                        <span className="text-zinc-200 font-medium">+{formatUZS(addonsTotal)}</span>
                      </div>
                    )}
                    {promoDiscount > 0 && (
                      <div className="flex justify-between text-emerald-400">
                        <span>Promo ({appliedPromo?.code})</span>
                        <span className="font-semibold">-{formatUZS(promoDiscount)}</span>
                      </div>
                    )}
                    {pointsDiscount > 0 && (
                      <div className="flex justify-between text-amber-400">
                        <span>Loyalty Points</span>
                        <span className="font-semibold">-{formatUZS(pointsDiscount)}</span>
                      </div>
                    )}
                    <div className="flex justify-between text-zinc-400">
                      <span>{t('serviceFee')}</span>
                      <span className="text-zinc-200 font-medium">{formatUZS(serviceFeeTotal)}</span>
                    </div>
                    <div className="flex justify-between items-baseline pt-2 border-t border-zinc-800">
                      <span className="font-display font-bold text-sm text-white">{t('total')}</span>
                      <span className="font-display font-extrabold text-xl text-white">{formatUZS(grandTotal)}</span>
                    </div>
                  </>
                )}
              </div>

              <button
                onClick={handleCheckout}
                disabled={selectedIds.length === 0 || submitting}
                className="w-full py-3 rounded-md bg-[#FF2E54] hover:bg-[#E11D48] disabled:bg-zinc-800 disabled:text-zinc-500 text-white font-bold text-sm transition-colors tabular-nums"
              >
                {submitting
                  ? t('confirming')
                  : !user
                  ? t('signInToBuy')
                  : selectedIds.length === 0
                  ? t('selectSeatsToContinue')
                  : splitMode && selectedSeats.length >= 2
                  ? `${t('payMyShare')} (${formatUZS((selectedSeats[0]?.seat_price || 0) + event.service_fee)})`
                  : `${t('payBtn')} ${formatUZS(grandTotal)}`}
              </button>

              {checkoutError && (
                <div className="mt-3 p-3 rounded bg-rose-950/60 border border-rose-800 text-xs text-rose-200 flex items-start gap-2">
                  <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-[#FF2E54]" />
                  <span>{checkoutError}</span>
                </div>
              )}

              {splitSuccess && (
                <div className="mt-4 p-3.5 rounded bg-sky-950/50 border border-sky-700 text-xs text-sky-200">
                  <div className="font-bold text-white mb-1">Split-Bill {splitSuccess.split_code} created</div>
                  <p className="mb-2.5">
                    Your share ({formatUZS(splitSuccess.organizer_paid)}) is paid and your friends received live 🔔 invites.
                  </p>
                  <button
                    onClick={onGoMyTickets}
                    className="w-full py-2 rounded bg-white text-zinc-950 font-semibold text-xs"
                  >
                    Track in My Tickets
                  </button>
                </div>
              )}

              {checkoutResult?.committed && (
                <div className="mt-4 space-y-3">
                  <div className="p-3.5 rounded bg-emerald-950/50 border border-emerald-800 text-emerald-200 text-xs">
                    <div className="font-bold flex items-center gap-1.5 mb-1 text-emerald-300">
                      <CheckCircle2 className="w-4 h-4" />
                      <span>Order {checkoutResult.order?.order_code} confirmed</span>
                    </div>
                    <p className="text-emerald-200/80 mb-2.5">
                      QR passes are live in My Tickets
                      {checkoutResult.order?.points_earned ? ` (+${checkoutResult.order.points_earned} loyalty pts earned)` : ''}.
                    </p>
                    <button
                      onClick={onGoMyTickets}
                      className="w-full py-2 rounded bg-white hover:bg-zinc-200 text-zinc-950 font-semibold text-xs"
                    >
                      Open My Tickets
                    </button>
                  </div>

                  {checkoutResult.tickets && checkoutResult.tickets[0] && (
                    <div className="rounded border border-zinc-800 bg-zinc-900 p-3 flex items-center justify-between gap-3">
                      <div className="min-w-0">
                        <div className="text-[11px] font-mono font-bold text-[#FF2E54] flex items-center gap-1">
                          <Ticket className="w-3 h-3" />
                          {checkoutResult.tickets[0].ticket_code}
                        </div>
                        <div className="font-bold text-xs text-white truncate mt-0.5">{event.title}</div>
                        <div className="text-[11px] text-zinc-400 mt-0.5">
                          {checkoutResult.tickets.length} seat(s), {checkoutResult.tickets[0].section_name}, Row{' '}
                          {checkoutResult.tickets[0].row_label}
                        </div>
                      </div>
                      <div className="bg-white p-1 rounded shrink-0">
                        <QrCodeSvg value={checkoutResult.tickets[0].ticket_code} size={56} />
                      </div>
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </aside>
      </div>

      {/* Below Box Office: Show Schedule / Setlist + Who's Going + Reviews */}
      <section className="mt-12 pt-10 border-t border-zinc-800/90 grid grid-cols-1 lg:grid-cols-3 gap-10">
        <div className="lg:col-span-2 space-y-10">
          <div>
            <div className="flex flex-wrap items-center gap-5 text-xs text-zinc-400 mb-3">
              <span className="text-[#FF2E54] font-semibold">{event.category_name}</span>
              <span className="inline-flex items-center gap-1.5">
                <Calendar className="w-3.5 h-3.5 text-zinc-500" /> {t('doorsOpen')} {event.doors_open}
              </span>
              <span className="inline-flex items-center gap-1.5">
                <MapPin className="w-3.5 h-3.5 text-zinc-500" /> {event.venue_name}, {event.venue_district}
              </span>
            </div>
            <h3 className="font-display font-bold text-xl text-white mb-2">{t('aboutShow')}</h3>
            <p className="text-sm text-zinc-400 leading-relaxed">{event.description}</p>

            {/* Who's Going Live Attendee Strip */}
            {goingCount > 0 && (
              <div className="mt-5 flex flex-wrap items-center gap-3 pt-5 border-t border-zinc-800/80">
                <div className="flex -space-x-2">
                  {attendees.slice(0, 5).map((name, i) => (
                    <span
                      key={i}
                      title={name}
                      className="w-8 h-8 rounded-full bg-zinc-800 border-2 border-[#09090B] text-[11px] font-bold text-white flex items-center justify-center"
                    >
                      {name.split(' ').map((w) => w[0]).slice(0, 2).join('')}
                    </span>
                  ))}
                </div>
                <div className="text-xs text-zinc-400">
                  <strong className="text-white">{goingCount} {t('fansGoing')}</strong> — {t('including')}{' '}
                  <span className="text-zinc-300">{attendees.slice(0, 3).join(', ')}</span>
                </div>
              </div>
            )}
          </div>

          {/* Show Schedule & Setlist Timeline */}
          {schedule.length > 0 && (
            <div>
              <h4 className="font-display font-bold text-base text-white mb-4">{t('showSchedule')}</h4>
              <div className="border-t border-b border-zinc-800/80 divide-y divide-zinc-800/80">
                {schedule.map((slot) => (
                  <div key={slot.schedule_id} className="py-3.5 flex items-start gap-5">
                    <span className="font-mono text-xs font-bold text-[#FF2E54] w-14 shrink-0 pt-0.5 tabular-nums">
                      {slot.slot_time}
                    </span>
                    <div>
                      <div className="text-sm font-semibold text-white">{slot.title}</div>
                      <div className="text-xs text-zinc-400 mt-0.5">{slot.detail}</div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Reviews */}
          <div>
            <div className="flex items-center gap-2.5 mb-4">
              <h4 className="font-display font-bold text-base text-white">{t('reviews')} ({reviews.length})</h4>
              {event.avg_rating > 0 && (
                <span className="inline-flex items-center gap-1 text-xs font-semibold text-amber-400 tabular-nums">
                  <Star className="w-3.5 h-3.5 fill-amber-400 text-amber-400" />
                  {event.avg_rating.toFixed(1)}
                </span>
              )}
            </div>
            <div className="divide-y divide-zinc-800/80 border-t border-b border-zinc-800/80">
              {reviews.map((rev) => (
                <div key={rev.review_id} className="py-4">
                  <div className="flex items-center justify-between mb-1.5">
                    <span className="text-xs font-semibold text-white">{rev.full_name}</span>
                    <span className="inline-flex items-center gap-0.5 text-amber-400">
                      {Array.from({ length: rev.rating }).map((_, i) => (
                        <Star key={i} className="w-3 h-3 fill-amber-400 text-amber-400" />
                      ))}
                    </span>
                  </div>
                  <p className="text-xs text-zinc-400 leading-relaxed">{rev.comment}</p>
                </div>
              ))}
            </div>
          </div>
        </div>

        <div className="bg-[#121216] rounded-lg border border-zinc-800 p-5 h-fit">
          <h3 className="font-display font-bold text-base text-white mb-4">{t('leaveReview')}</h3>
          <form onSubmit={handleSubmitReview} className="space-y-3.5">
            <div>
              <label className="block text-xs text-zinc-400 mb-1.5">{t('ratingLabel')}</label>
              <div className="flex gap-1.5">
                {[1, 2, 3, 4, 5].map((n) => (
                  <button
                    key={n}
                    type="button"
                    onClick={() => setReviewRating(n)}
                    className={`w-9 h-9 rounded border flex items-center justify-center transition-colors ${
                      reviewRating >= n
                        ? 'bg-amber-500/15 border-amber-500/60 text-amber-400'
                        : 'bg-zinc-900 border-zinc-800 text-zinc-600'
                    }`}
                  >
                    <Star className={`w-4 h-4 ${reviewRating >= n ? 'fill-amber-400' : ''}`} />
                  </button>
                ))}
              </div>
            </div>
            <div>
              <label className="block text-xs text-zinc-400 mb-1.5">{t('commentLabel')}</label>
              <textarea
                rows={3}
                value={reviewComment}
                onChange={(e) => setReviewComment(e.target.value)}
                placeholder={t('reviewPlaceholder')}
                className="w-full p-3 rounded bg-zinc-900 border border-zinc-800 text-sm text-white placeholder:text-zinc-600 focus:border-zinc-500 focus:outline-none"
                required
              />
            </div>
            <button
              type="submit"
              disabled={reviewSaving}
              className="w-full py-2.5 rounded-md bg-white hover:bg-zinc-200 text-zinc-950 text-sm font-semibold disabled:opacity-50"
            >
              {reviewSaving ? '...' : user ? t('postReview') : t('signIn')}
            </button>
          </form>
        </div>
      </section>

      {/* Instant Order Confirmed Modal with Scannable ISO QR Passes */}
      {orderModalOpen && checkoutResult?.committed && (
        <div
          onClick={() => setOrderModalOpen(false)}
          className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="bg-[#121216] border border-zinc-800 rounded-xl max-w-lg w-full p-6 shadow-2xl max-h-[88vh] overflow-y-auto"
          >
            <div className="flex items-start justify-between gap-3 mb-4">
              <div className="flex items-center gap-2.5">
                <span className="w-9 h-9 rounded-full bg-emerald-500/15 border border-emerald-500/40 text-emerald-400 flex items-center justify-center shrink-0">
                  <CheckCircle2 className="w-5 h-5" />
                </span>
                <div>
                  <h3 className="font-display font-bold text-lg text-white">{t('orderConfirmed')}</h3>
                  <p className="text-xs text-zinc-400">
                    {checkoutResult.order?.order_code} · {formatUZS(checkoutResult.order?.total_amount || 0)}
                    {checkoutResult.order?.points_earned ? ` · +${checkoutResult.order.points_earned} pts` : ''}
                  </p>
                </div>
              </div>
              <button onClick={() => setOrderModalOpen(false)} className="text-zinc-500 hover:text-white" aria-label="Close">
                <X className="w-5 h-5" />
              </button>
            </div>

            <p className="text-xs text-zinc-400 mb-4">{t('orderConfirmedSub')}</p>

            <div className="space-y-2.5 mb-5">
              {(checkoutResult.tickets || []).map((tk) => (
                <div
                  key={tk.ticket_code}
                  className="p-3.5 rounded-lg bg-[#09090B] border border-zinc-800 flex items-center justify-between gap-4"
                >
                  <div className="min-w-0">
                    <div className="font-mono text-xs font-bold text-[#FF2E54]">{tk.ticket_code}</div>
                    <div className="text-sm font-bold text-white truncate mt-0.5">{event.title}</div>
                    <div className="text-xs text-zinc-400 mt-0.5">
                      {tk.section_name} · Row {tk.row_label}, #{tk.seat_number}
                    </div>
                  </div>
                  <div className="bg-white p-1.5 rounded shrink-0">
                    <QrCodeSvg value={tk.ticket_code} size={64} />
                  </div>
                </div>
              ))}
            </div>

            <div className="flex items-center gap-2.5">
              <button
                onClick={() => {
                  setOrderModalOpen(false);
                  onGoMyTickets();
                }}
                className="flex-1 py-2.5 rounded-md bg-[#FF2E54] hover:bg-[#E11D48] text-white text-sm font-semibold"
              >
                {t('viewInMyTickets')}
              </button>
              <button
                onClick={() => setOrderModalOpen(false)}
                className="px-4 py-2.5 rounded-md border border-zinc-700 hover:bg-zinc-800 text-zinc-200 text-sm font-semibold"
              >
                {t('close')}
              </button>
            </div>
          </div>
        </div>
      )}
    </main>
  );
};
