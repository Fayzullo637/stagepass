import React, { useEffect, useState, useCallback } from 'react';
import type { Category, EventCatalogItem, User, Venue } from './types';
import { apiFetch, getStoredToken, setStoredToken } from './api';
import { Navbar, type ActivePage } from './components/Navbar';
import { HomeView } from './components/HomeView';
import { SeatMapView } from './components/SeatMapView';
import { MyTicketsView } from './components/MyTicketsView';
import { OrganizerStudioView } from './components/OrganizerStudioView';
import { DatabaseDefenseView } from './components/DatabaseDefenseView';
import { AuthModal, ProfileModal, WalletTopUpModal } from './components/AuthModal';
import { useI18n } from './i18n';

function parseHashRoute(): { page: ActivePage; eventId?: number } {
  const raw = window.location.hash.replace(/^#\/?/, '').trim();
  if (raw.startsWith('event/')) {
    const id = Number(raw.split('/')[1]);
    if (Number.isFinite(id) && id > 0) return { page: 'seatmap', eventId: id };
  }
  if (raw === 'tickets') return { page: 'tickets' };
  if (raw === 'studio') return { page: 'studio' };
  if (raw === 'sql-lab') return { page: 'db' };
  return { page: 'home' };
}

function toHashRoute(page: ActivePage, eventId?: number): string {
  if (page === 'seatmap' && eventId) return `#/event/${eventId}`;
  if (page === 'tickets') return '#/tickets';
  if (page === 'studio') return '#/studio';
  if (page === 'db') return '#/sql-lab';
  return '#/';
}

export function App() {
  const { t } = useI18n();
  const initial = parseHashRoute();
  const [page, setPage] = useState<ActivePage>(initial.page);
  const [activeEventId, setActiveEventId] = useState<number>(initial.eventId || 1);
  const [user, setUser] = useState<User | null>(null);

  const [events, setEvents] = useState<EventCatalogItem[]>([]);
  const [allEventsCache, setAllEventsCache] = useState<EventCatalogItem[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [venues, setVenues] = useState<Venue[]>([]);
  const [savedEventIds, setSavedEventIds] = useState<number[]>([]);
  const [loadingEvents, setLoadingEvents] = useState(true);

  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('all');
  const [selectedVenueId, setSelectedVenueId] = useState<number | null>(null);

  // Modals
  const [authModalMode, setAuthModalMode] = useState<'login' | 'register' | null>(null);
  const [walletModalOpen, setWalletModalOpen] = useState(false);
  const [profileModalOpen, setProfileModalOpen] = useState(false);

  const refreshSaved = useCallback(async () => {
    try {
      const res = await apiFetch<{ event_ids: number[] }>('/api/saved-events');
      setSavedEventIds(res.event_ids);
    } catch {
      setSavedEventIds([]);
    }
  }, []);

  const refreshUser = useCallback(async () => {
    try {
      const me = await apiFetch<User>('/api/auth/me');
      setUser(me);
      await refreshSaved();
    } catch {
      setStoredToken(null);
      setUser(null);
      setSavedEventIds([]);
    }
  }, [refreshSaved]);

  const handleTopUp = useCallback(
    async (amount: number) => {
      await apiFetch('/api/auth/topup', { method: 'POST', body: JSON.stringify({ amount }) });
      await refreshUser();
    },
    [refreshUser]
  );

  const handleProfileUpdate = useCallback(
    async (fullName: string, phone: string) => {
      await apiFetch('/api/auth/profile', {
        method: 'PUT',
        body: JSON.stringify({ full_name: fullName, phone }),
      });
      await refreshUser();
    },
    [refreshUser]
  );

  const handleToggleSave = useCallback(
    async (eventId: number) => {
      if (!user) {
        setAuthModalMode('login');
        return;
      }
      const res = await apiFetch<{ event_id: number; saved: boolean }>(`/api/saved-events/${eventId}/toggle`, {
        method: 'POST',
      });
      setSavedEventIds((prev) =>
        res.saved ? Array.from(new Set([...prev, eventId])) : prev.filter((id) => id !== eventId)
      );
    },
    [user]
  );

  const handleLogout = useCallback(() => {
    setStoredToken(null);
    setUser(null);
    setSavedEventIds([]);
  }, []);

  const loadCatalog = useCallback(async () => {
    setLoadingEvents(true);
    try {
      const params = new URLSearchParams();
      if (searchQuery.trim()) params.set('search', searchQuery.trim());
      if (selectedCategory !== 'all') params.set('category', selectedCategory);
      if (selectedVenueId) params.set('venue_id', String(selectedVenueId));
      const qs = params.toString();
      const evs = await apiFetch<EventCatalogItem[]>(`/api/events${qs ? `?${qs}` : ''}`);
      setEvents(evs);
      if (!qs) setAllEventsCache(evs);
    } finally {
      setLoadingEvents(false);
    }
  }, [searchQuery, selectedCategory, selectedVenueId]);

  useEffect(() => {
    Promise.all([
      apiFetch<Category[]>('/api/categories'),
      apiFetch<Venue[]>('/api/venues'),
    ]).then(([cats, vens]) => {
      setCategories(cats);
      setVenues(vens);
    });

    if (getStoredToken()) {
      refreshUser();
    }
  }, [refreshUser]);

  useEffect(() => {
    loadCatalog();
  }, [loadCatalog]);

  useEffect(() => {
    const onHashChange = () => {
      const next = parseHashRoute();
      setPage(next.page);
      if (next.eventId) setActiveEventId(next.eventId);
    };
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  const openEvent = (eventId: number) => {
    setActiveEventId(eventId);
    setPage('seatmap');
    const hash = toHashRoute('seatmap', eventId);
    if (window.location.hash !== hash) window.location.hash = hash;
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const navigate = (next: ActivePage) => {
    setPage(next);
    const hash = toHashRoute(next, next === 'seatmap' ? activeEventId : undefined);
    if (window.location.hash !== hash) window.location.hash = hash;
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  return (
    <div className="min-h-screen flex flex-col bg-[#09090B] text-zinc-100">
      <Navbar
        page={page}
        onNavigate={navigate}
        events={allEventsCache}
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        onOpenEvent={openEvent}
        user={user}
        onOpenAuth={(mode) => setAuthModalMode(mode)}
        onOpenWallet={() => setWalletModalOpen(true)}
        onOpenProfile={() => setProfileModalOpen(true)}
        onRefreshUser={refreshUser}
        onLogout={handleLogout}
      />

      <div className="flex-1">
        {page === 'home' && (
          <HomeView
            events={events}
            categories={categories}
            venues={venues}
            user={user}
            savedEventIds={savedEventIds}
            onToggleSave={handleToggleSave}
            selectedCategory={selectedCategory}
            onSelectCategory={setSelectedCategory}
            selectedVenueId={selectedVenueId}
            onSelectVenueId={setSelectedVenueId}
            searchQuery={searchQuery}
            onSearchChange={setSearchQuery}
            onOpenEvent={openEvent}
            onRefreshUser={refreshUser}
            onGoMyTickets={() => navigate('tickets')}
            onRequireAuth={() => setAuthModalMode('login')}
            loading={loadingEvents}
          />
        )}

        {page === 'seatmap' && (
          <SeatMapView
            eventId={activeEventId}
            user={user}
            isSaved={savedEventIds.includes(activeEventId)}
            onToggleSave={handleToggleSave}
            onBack={() => {
              loadCatalog();
              navigate('home');
            }}
            onRefreshUser={refreshUser}
            onGoMyTickets={() => navigate('tickets')}
            onOpenWallet={() => setWalletModalOpen(true)}
            onRequireAuth={() => setAuthModalMode('login')}
          />
        )}

        {page === 'tickets' && (
          <MyTicketsView
            user={user}
            onRefreshUser={refreshUser}
            onOpenEvent={openEvent}
            onBrowseEvents={() => navigate('home')}
            onOpenWallet={() => setWalletModalOpen(true)}
            onRequireAuth={() => setAuthModalMode('login')}
          />
        )}

        {page === 'studio' && (
          <OrganizerStudioView
            user={user}
            venues={venues}
            categories={categories}
            onRequireAuth={() => setAuthModalMode('login')}
            onEventsChanged={loadCatalog}
          />
        )}

        {page === 'db' && (
          <DatabaseDefenseView
            user={user}
            onRequireAuth={() => setAuthModalMode('login')}
            onDatabaseReset={async () => {
              await Promise.all([loadCatalog(), refreshUser()]);
            }}
          />
        )}
      </div>

      {/* Clean Real-World Consumer Footer — Staff & Admin tools only visible to authorized roles */}
      <footer className="border-t border-zinc-800/90 bg-[#09090B] mt-auto">
        <div className="max-w-[1360px] mx-auto px-4 sm:px-6 py-7 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 text-xs text-zinc-500">
          <div className="flex items-center gap-3">
            <span className="font-display font-extrabold tracking-tight text-white text-sm">STAGEPASS</span>
            <span className="text-zinc-600">/</span>
            <span>Tashkent Live Box Office</span>
          </div>
          <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
            <button onClick={() => navigate('home')} className="hover:text-zinc-200 transition-colors">
              {t('events')}
            </button>
            <button onClick={() => navigate('tickets')} className="hover:text-zinc-200 transition-colors">
              {t('myTickets')}
            </button>
            {user && (user.role === 'ORGANIZER' || user.role === 'ADMIN') && (
              <button onClick={() => navigate('studio')} className="hover:text-zinc-200 transition-colors">
                {t('organizerPortal')}
              </button>
            )}
            {user && user.role === 'ADMIN' && (
              <button onClick={() => navigate('db')} className="hover:text-zinc-200 transition-colors font-mono">
                {t('dbInspector')}
              </button>
            )}
          </div>
        </div>
      </footer>

      {authModalMode && (
        <AuthModal
          mode={authModalMode}
          onClose={() => setAuthModalMode(null)}
          onAuthSuccess={refreshUser}
        />
      )}

      {walletModalOpen && user && (
        <WalletTopUpModal
          currentBalance={user.wallet_balance}
          onClose={() => setWalletModalOpen(false)}
          onTopUp={handleTopUp}
        />
      )}

      {profileModalOpen && user && (
        <ProfileModal
          user={user}
          onClose={() => setProfileModalOpen(false)}
          onSave={handleProfileUpdate}
        />
      )}
    </div>
  );
}

export default App;
