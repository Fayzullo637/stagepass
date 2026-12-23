import React, { useState, useRef, useEffect, useMemo } from 'react';
import {
  Ticket,
  Search,
  Database,
  LayoutDashboard,
  Wallet,
  ChevronDown,
  Plus,
  LogOut,
  LogIn,
  X,
  Settings,
  MapPin,
  Bell,
  Award,
  Check,
} from 'lucide-react';
import type { EventCatalogItem, NotificationItem, User } from '../types';
import { apiFetch, formatUZS, parseEventDateBadge } from '../api';
import { useI18n, type Lang } from '../i18n';

export type ActivePage = 'home' | 'seatmap' | 'tickets' | 'studio' | 'db';

interface NavbarProps {
  page: ActivePage;
  onNavigate: (page: ActivePage) => void;
  events: EventCatalogItem[];
  searchQuery: string;
  onSearchChange: (q: string) => void;
  onOpenEvent: (eventId: number) => void;
  user: User | null;
  onOpenAuth: (mode: 'login' | 'register') => void;
  onOpenWallet: () => void;
  onOpenProfile: () => void;
  onRefreshUser: () => Promise<void>;
  onLogout: () => void;
}

export const Navbar: React.FC<NavbarProps> = ({
  page,
  onNavigate,
  events,
  searchQuery,
  onSearchChange,
  onOpenEvent,
  user,
  onOpenAuth,
  onOpenWallet,
  onOpenProfile,
  onRefreshUser,
  onLogout,
}) => {
  const { lang, setLang, t } = useI18n();
  const [menuOpen, setMenuOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifs, setNotifs] = useState<NotificationItem[]>([]);
  const [notifBusy, setNotifBusy] = useState<number | null>(null);
  const [notifMsg, setNotifMsg] = useState<string | null>(null);
  const [searchFocused, setSearchFocused] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const notifRef = useRef<HTMLDivElement>(null);
  const searchRef = useRef<HTMLDivElement>(null);

  const loadNotifications = async () => {
    if (!user) return;
    try {
      const list = await apiFetch<NotificationItem[]>('/api/notifications');
      setNotifs(list);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    if (!user) return;
    const timer = window.setInterval(() => {
      onRefreshUser().catch(() => {});
    }, 20000);
    return () => window.clearInterval(timer);
  }, [user?.user_id]);

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) {
        setNotifOpen(false);
      }
      if (searchRef.current && !searchRef.current.contains(e.target as Node)) {
        setSearchFocused(false);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, []);

  const handleOpenNotifs = async () => {
    const next = !notifOpen;
    setNotifOpen(next);
    setNotifMsg(null);
    if (next) await loadNotifications();
  };

  const handleMarkAllRead = async () => {
    await apiFetch('/api/notifications/read-all', { method: 'POST' });
    await Promise.all([loadNotifications(), onRefreshUser()]);
  };

  const handleSplitAction = async (splitId: number, action: 'pay' | 'decline') => {
    setNotifBusy(splitId);
    setNotifMsg(null);
    try {
      await apiFetch(`/api/splits/${splitId}/${action}`, { method: 'POST' });
      setNotifMsg(action === 'pay' ? 'Split share paid! Passes issued to My Tickets.' : 'Split invite declined & seats released.');
      await Promise.all([loadNotifications(), onRefreshUser()]);
    } catch (err: any) {
      setNotifMsg(err.message);
    } finally {
      setNotifBusy(null);
    }
  };

  const instantMatches = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return [];
    return events
      .filter(
        (ev) =>
          ev.title.toLowerCase().includes(q) ||
          ev.venue_name.toLowerCase().includes(q) ||
          ev.artist.toLowerCase().includes(q) ||
          ev.category_name.toLowerCase().includes(q)
      )
      .slice(0, 5);
  }, [events, searchQuery]);

  const initials = user
    ? user.full_name
        .split(' ')
        .map((w) => w[0])
        .slice(0, 2)
        .join('')
        .toUpperCase()
    : 'SP';

  const isStaff = user && (user.role === 'ORGANIZER' || user.role === 'ADMIN');
  const isAdmin = user?.role === 'ADMIN';

  return (
    <header className="sticky top-0 z-40 h-16 bg-[#09090B]/95 backdrop-blur-sm border-b border-zinc-800/90">
      <div className="max-w-[1360px] mx-auto h-full px-4 sm:px-6 flex items-center justify-between gap-3 sm:gap-5">
        {/* Brand Wordmark */}
        <div className="flex items-center gap-5 shrink-0">
          <button
            onClick={() => onNavigate('home')}
            className="flex items-center gap-2.5 group focus:outline-none"
          >
            <span className="w-7 h-7 rounded bg-[#FF2E54] text-white flex items-center justify-center">
              <Ticket className="w-4 h-4 -rotate-12" />
            </span>
            <span className="font-display font-extrabold text-[16px] sm:text-[17px] tracking-tight text-white">
              STAGEPASS
            </span>
          </button>

          <span className="hidden lg:inline-flex items-center gap-1 text-xs text-zinc-500 border-l border-zinc-800 pl-4">
            <MapPin className="w-3.5 h-3.5 text-zinc-500" />
            <span>{t('city')}</span>
          </span>
        </div>

        {/* Live Instant Search Bar (Never kicks you off SeatMap while typing!) */}
        <div ref={searchRef} className="hidden md:block flex-1 max-w-md relative">
          <Search className="w-4 h-4 text-zinc-500 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            value={searchQuery}
            onFocus={() => setSearchFocused(true)}
            onChange={(e) => onSearchChange(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && searchQuery.trim()) {
                setSearchFocused(false);
                if (page !== 'home') onNavigate('home');
              }
              if (e.key === 'Escape') setSearchFocused(false);
            }}
            placeholder={t('searchPlaceholder')}
            className="w-full h-9 pl-10 pr-8 rounded-md bg-zinc-900 border border-zinc-800 text-sm text-zinc-100 placeholder:text-zinc-500 focus:bg-zinc-900 focus:border-zinc-500 focus:outline-none transition-colors"
          />
          {searchQuery && (
            <button
              onClick={() => onSearchChange('')}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 text-zinc-500 hover:text-zinc-200"
              aria-label="Clear search"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}

          {/* Live Search Results Dropdown */}
          {searchFocused && searchQuery.trim().length > 0 && (
            <div className="absolute left-0 right-0 mt-1.5 bg-[#121216] border border-zinc-800 rounded-lg shadow-2xl overflow-hidden z-50">
              {instantMatches.length === 0 ? (
                <div className="px-4 py-4 text-xs text-zinc-500">
                  No events matching "{searchQuery}"
                </div>
              ) : (
                <div className="divide-y divide-zinc-800/80">
                  {instantMatches.map((ev) => (
                    <button
                      key={ev.event_id}
                      onClick={() => {
                        setSearchFocused(false);
                        onOpenEvent(ev.event_id);
                      }}
                      className="w-full px-3.5 py-2.5 flex items-center gap-3 hover:bg-zinc-800/70 text-left transition-colors"
                    >
                      <img
                        src={ev.poster_url}
                        alt={ev.title}
                        className="w-11 h-8 rounded object-cover shrink-0 bg-zinc-900"
                      />
                      <div className="min-w-0 flex-1">
                        <div className="text-xs font-semibold text-white truncate">{ev.title}</div>
                        <div className="text-[11px] text-zinc-400 truncate">
                          {ev.venue_name} — {parseEventDateBadge(ev.event_date).formatted}
                        </div>
                      </div>
                      <span className="text-xs font-semibold text-zinc-200 tabular-nums shrink-0">
                        {formatUZS(ev.min_price)}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Pure Consumer Right Nav (Zero Academic Clutter in Header!) */}
        <nav className="flex items-center gap-1.5 sm:gap-2 shrink-0">
          {/* Compact 3-Language Switcher (EN | UZ | RU) */}
          <div className="hidden sm:inline-flex items-center rounded-md border border-zinc-800 bg-zinc-900 p-0.5 text-[11px] font-semibold">
            {(['en', 'uz', 'ru'] as Lang[]).map((code) => (
              <button
                key={code}
                onClick={() => setLang(code)}
                className={`px-1.5 py-1 rounded uppercase transition-colors ${
                  lang === code ? 'bg-zinc-100 text-zinc-950' : 'text-zinc-500 hover:text-zinc-200'
                }`}
              >
                {code}
              </button>
            ))}
          </div>

          <button
            onClick={() => onNavigate('home')}
            className={`hidden sm:inline-flex px-3 py-1.5 rounded-md text-sm font-medium transition-colors ${
              page === 'home' ? 'text-white bg-zinc-800/90' : 'text-zinc-400 hover:text-white'
            }`}
          >
            {t('events')}
          </button>

          <button
            onClick={() => onNavigate('tickets')}
            className={`px-2.5 sm:px-3 py-1.5 rounded-md text-xs sm:text-sm font-medium whitespace-nowrap transition-colors flex items-center gap-1.5 ${
              page === 'tickets' ? 'text-white bg-zinc-800/90' : 'text-zinc-300 hover:text-white hover:bg-zinc-900'
            }`}
          >
            <span>{t('myTickets')}</span>
            {user && (user.active_tickets_count ?? 0) > 0 && (
              <span className="text-[11px] font-semibold px-1.5 py-0.5 rounded bg-[#FF2E54] text-white tabular-nums leading-none">
                {user.active_tickets_count}
              </span>
            )}
          </button>

          {/* Show Studio shortcut in navbar ONLY when signed in as Staff (Organizer/Admin) */}
          {isStaff && (
            <button
              onClick={() => onNavigate('studio')}
              className={`px-2.5 sm:px-3 py-1.5 rounded-md text-xs sm:text-sm font-medium whitespace-nowrap transition-colors flex items-center gap-1.5 ${
                page === 'studio' ? 'text-white bg-zinc-800/90' : 'text-zinc-300 hover:text-white hover:bg-zinc-900'
              }`}
            >
              <LayoutDashboard className="w-3.5 h-3.5 hidden sm:inline" />
              <span>Studio</span>
            </button>
          )}

          {/* Live Notifications Bell (Split-Bill Invites, Waitlist Alerts, Resale Sales) */}
          {user && (
            <div className="relative" ref={notifRef}>
              <button
                onClick={handleOpenNotifs}
                className="relative w-9 h-9 rounded-md border border-zinc-800 bg-zinc-900/90 hover:border-zinc-600 text-zinc-300 hover:text-white flex items-center justify-center transition-colors"
                aria-label="Notifications"
                title="Notifications"
              >
                <Bell className="w-4 h-4" />
                {(user.unread_notifications ?? 0) > 0 && (
                  <span className="absolute -top-1 -right-1 min-w-[16px] h-4 px-1 rounded-full bg-[#FF2E54] text-white text-[10px] font-bold flex items-center justify-center tabular-nums">
                    {user.unread_notifications}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 sm:w-96 bg-[#121216] rounded-lg shadow-2xl border border-zinc-800 overflow-hidden z-50">
                  <div className="px-4 py-3 border-b border-zinc-800 flex items-center justify-between">
                    <span className="font-display font-bold text-sm text-white">{t('notifications')}</span>
                    <button
                      onClick={handleMarkAllRead}
                      className="text-[11px] font-medium text-zinc-400 hover:text-white inline-flex items-center gap-1"
                    >
                      <Check className="w-3 h-3" />
                      {t('markAllRead')}
                    </button>
                  </div>

                  {notifMsg && (
                    <div className="px-4 py-2 bg-emerald-950/60 border-b border-emerald-900/80 text-xs text-emerald-300">
                      {notifMsg}
                    </div>
                  )}

                  <div className="max-h-80 overflow-y-auto divide-y divide-zinc-800/80">
                    {notifs.length === 0 ? (
                      <div className="p-6 text-center text-xs text-zinc-500">No notifications yet.</div>
                    ) : (
                      notifs.map((n) => (
                        <div key={n.notif_id} className={`p-3.5 text-xs ${n.is_read ? 'opacity-70' : 'bg-zinc-900/40'}`}>
                          <div className="flex items-start justify-between gap-2">
                            <span className="font-semibold text-white">{n.title}</span>
                            {!n.is_read && <span className="w-2 h-2 rounded-full bg-[#FF2E54] shrink-0 mt-1" />}
                          </div>
                          <p className="text-zinc-400 mt-1 leading-relaxed">{n.body}</p>
                          {n.kind === 'SPLIT_INVITE' && n.ref_id && !n.is_read && (
                            <div className="mt-2.5 flex items-center gap-2">
                              <button
                                disabled={notifBusy === n.ref_id}
                                onClick={() => handleSplitAction(n.ref_id!, 'pay')}
                                className="px-3 py-1 rounded bg-[#FF2E54] hover:bg-[#E11D48] text-white text-[11px] font-semibold"
                              >
                                {notifBusy === n.ref_id ? '...' : t('payMyShare')}
                              </button>
                              <button
                                disabled={notifBusy === n.ref_id}
                                onClick={() => handleSplitAction(n.ref_id!, 'decline')}
                                className="px-2.5 py-1 rounded border border-zinc-700 hover:bg-zinc-800 text-zinc-300 text-[11px] font-medium"
                              >
                                {t('decline')}
                              </button>
                            </div>
                          )}
                          {n.kind === 'WAITLIST_OPEN' && n.ref_id && (
                            <button
                              onClick={() => {
                                setNotifOpen(false);
                                onOpenEvent(n.ref_id!);
                              }}
                              className="mt-2 text-[11px] font-semibold text-[#FF2E54] hover:underline"
                            >
                              View Available Seat
                            </button>
                          )}
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Account Menu or Sign In / Sign Up */}
          {!user ? (
            <div className="ml-1 flex items-center gap-1.5">
              <button
                onClick={() => onOpenAuth('login')}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-zinc-700 hover:border-zinc-500 text-zinc-200 hover:text-white text-xs sm:text-sm font-medium transition-colors"
              >
                <LogIn className="w-3.5 h-3.5" />
                <span>{t('signIn')}</span>
              </button>
              <button
                onClick={() => onOpenAuth('register')}
                className="hidden sm:inline-flex items-center px-3.5 py-1.5 rounded-md bg-[#FF2E54] hover:bg-[#E11D48] text-white text-xs sm:text-sm font-semibold transition-colors"
              >
                {t('signUp')}
              </button>
            </div>
          ) : (
            <div className="relative ml-1" ref={menuRef}>
              <button
                onClick={() => setMenuOpen((o) => !o)}
                className="flex items-center gap-2 pl-1 pr-2 py-1 rounded-md border border-zinc-800 bg-zinc-900/90 hover:border-zinc-600 transition-colors"
              >
                <span className="w-7 h-7 rounded bg-zinc-100 text-zinc-950 text-xs font-bold flex items-center justify-center">
                  {initials}
                </span>
                <span className="hidden lg:inline text-xs font-semibold text-zinc-200 max-w-[100px] truncate">
                  {user.full_name.split(' ')[0]}
                </span>
                <ChevronDown className="w-3.5 h-3.5 text-zinc-500" />
              </button>

              {menuOpen && (
                <div className="absolute right-0 mt-2 w-72 bg-[#121216] rounded-lg shadow-2xl border border-zinc-800 p-3 z-50">
                  <div className="p-3 rounded-md bg-zinc-900/80 border border-zinc-800/90 mb-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <div className="min-w-0">
                        <div className="text-sm font-bold text-white truncate">{user.full_name}</div>
                        <div className="text-xs text-zinc-400 truncate">{user.email}</div>
                      </div>
                      <span className="text-[10px] font-semibold px-2 py-0.5 rounded bg-zinc-800 text-zinc-300 uppercase shrink-0">
                        {user.role}
                      </span>
                    </div>
                    <div className="mt-3 pt-2.5 border-t border-zinc-800 flex items-center justify-between">
                      <div className="flex items-center gap-1.5 text-xs text-zinc-300">
                        <Wallet className="w-3.5 h-3.5 text-emerald-400" />
                        <span className="font-semibold text-white tabular-nums">
                          {formatUZS(user.wallet_balance)}
                        </span>
                      </div>
                      <button
                        onClick={() => {
                          setMenuOpen(false);
                          onOpenWallet();
                        }}
                        className="text-xs font-semibold text-[#FF2E54] hover:text-rose-400 flex items-center gap-0.5"
                      >
                        <Plus className="w-3 h-3" />
                        {t('topUp')}
                      </button>
                    </div>
                    <div className="mt-2 pt-2 border-t border-zinc-800/80 flex items-center justify-between text-[11px]">
                      <span className="inline-flex items-center gap-1 text-amber-400 font-semibold">
                        <Award className="w-3.5 h-3.5" />
                        {user.loyalty_tier || 'BRONZE'} Club
                      </span>
                      <span className="text-zinc-400 font-mono tabular-nums">
                        {user.loyalty_points ?? 0} pts
                      </span>
                    </div>
                  </div>

                  {/* Mobile Language Switcher inside Menu */}
                  <div className="sm:hidden flex items-center justify-between px-3 py-2 mb-2 rounded-md bg-zinc-900/70 border border-zinc-800/80 text-xs">
                    <span className="text-zinc-400">{t('language')}</span>
                    <div className="inline-flex rounded bg-zinc-950 p-0.5 text-[11px] font-semibold">
                      {(['en', 'uz', 'ru'] as Lang[]).map((code) => (
                        <button
                          key={code}
                          onClick={() => setLang(code)}
                          className={`px-2 py-0.5 rounded uppercase ${
                            lang === code ? 'bg-white text-zinc-950' : 'text-zinc-400'
                          }`}
                        >
                          {code}
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Primary Account Actions — strictly role-scoped */}
                  <div className="space-y-1 text-xs">
                    <button
                      onClick={() => {
                        setMenuOpen(false);
                        onOpenProfile();
                      }}
                      className="w-full px-3 py-2 rounded-md hover:bg-zinc-800/80 text-zinc-200 font-medium flex items-center gap-2.5"
                    >
                      <Settings className="w-3.5 h-3.5 text-zinc-400" />
                      <span>{t('editProfile')}</span>
                    </button>
                    {isStaff && (
                      <button
                        onClick={() => {
                          setMenuOpen(false);
                          onNavigate('studio');
                        }}
                        className="w-full px-3 py-2 rounded-md hover:bg-zinc-800/80 text-zinc-200 font-medium flex items-center gap-2.5"
                      >
                        <LayoutDashboard className="w-3.5 h-3.5 text-zinc-400" />
                        <span>{t('organizerPortal')}</span>
                      </button>
                    )}
                    {isAdmin && (
                      <button
                        onClick={() => {
                          setMenuOpen(false);
                          onNavigate('db');
                        }}
                        className="w-full px-3 py-2 rounded-md hover:bg-zinc-800/80 text-zinc-200 font-medium flex items-center gap-2.5"
                      >
                        <Database className="w-3.5 h-3.5 text-zinc-400" />
                        <span>{t('dbInspector')}</span>
                      </button>
                    )}
                  </div>

                  <button
                    onClick={() => {
                      onLogout();
                      setMenuOpen(false);
                    }}
                    className="w-full mt-2 pt-2 border-t border-zinc-800/90 text-xs font-medium text-zinc-400 hover:text-[#FF2E54] flex items-center justify-center gap-1.5 py-1.5"
                  >
                    <LogOut className="w-3.5 h-3.5" />
                    {t('signOut')}
                  </button>
                </div>
              )}
            </div>
          )}
        </nav>
      </div>
    </header>
  );
};
