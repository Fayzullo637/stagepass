import React, { useEffect, useMemo, useState } from 'react';
import {
  Calendar,
  MapPin,
  Search,
  Heart,
  SlidersHorizontal,
  LayoutGrid,
  Repeat,
  ShieldCheck,
  CheckCircle2,
  AlertTriangle,
} from 'lucide-react';
import type { Category, EventCatalogItem, ResaleListingItem, User, Venue } from '../types';
import { apiFetch, formatUZS, parseEventDateBadge } from '../api';
import { useI18n } from '../i18n';
import { EventCalendarView } from './EventCalendarView';
import { TashkentVenuesMap } from './TashkentVenuesMap';

interface HomeViewProps {
  events: EventCatalogItem[];
  categories: Category[];
  venues: Venue[];
  user: User | null;
  savedEventIds: number[];
  onToggleSave: (eventId: number) => Promise<void>;
  selectedCategory: string;
  onSelectCategory: (slug: string) => void;
  selectedVenueId: number | null;
  onSelectVenueId: (id: number | null) => void;
  searchQuery: string;
  onSearchChange: (q: string) => void;
  onOpenEvent: (eventId: number) => void;
  onRefreshUser: () => Promise<void>;
  onGoMyTickets: () => void;
  onRequireAuth: () => void;
  loading: boolean;
}

type SortKey = 'featured' | 'price_asc' | 'price_desc' | 'rating' | 'scarcity';

export const HomeView: React.FC<HomeViewProps> = ({
  events,
  categories,
  venues,
  user,
  savedEventIds,
  onToggleSave,
  selectedCategory,
  onSelectCategory,
  selectedVenueId,
  onSelectVenueId,
  searchQuery,
  onSearchChange,
  onOpenEvent,
  onRefreshUser,
  onGoMyTickets,
  onRequireAuth,
  loading,
}) => {
  const { t, catName } = useI18n();
  const [sortBy, setSortBy] = useState<SortKey>('featured');
  const [onlySaved, setOnlySaved] = useState(false);
  const [viewMode, setViewMode] = useState<'grid' | 'calendar' | 'resale'>('grid');
  const [resaleList, setResaleList] = useState<ResaleListingItem[]>([]);
  const [buyingResaleId, setBuyingResaleId] = useState<number | null>(null);
  const [resaleNotice, setResaleNotice] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const loadResale = async () => {
    try {
      const rows = await apiFetch<ResaleListingItem[]>('/api/resale');
      setResaleList(rows);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadResale();
  }, []);

  const handleBuyResale = async (item: ResaleListingItem) => {
    if (!user) {
      onRequireAuth();
      return;
    }
    setBuyingResaleId(item.listing_id);
    setResaleNotice(null);
    try {
      const res = await apiFetch<any>(`/api/resale/${item.listing_id}/buy`, { method: 'POST' });
      setResaleNotice({
        type: 'ok',
        text: `Verified resale pass ${res.new_ticket_code} transferred to your account (old QR voided).`,
      });
      await Promise.all([loadResale(), onRefreshUser()]);
    } catch (err: any) {
      setResaleNotice({ type: 'err', text: err.message });
    } finally {
      setBuyingResaleId(null);
    }
  };

  const featuredEvent = events.find((e) => e.is_featured === 1) || events[0];
  const showHero = Boolean(featuredEvent && !searchQuery && selectedCategory === 'all' && !selectedVenueId && !onlySaved);

  const visibleEvents = useMemo(() => {
    let list = [...events];
    if (onlySaved) {
      list = list.filter((e) => savedEventIds.includes(e.event_id));
    }
    if (showHero && viewMode === 'grid' && featuredEvent && sortBy === 'featured') {
      list = list.filter((e) => e.event_id !== featuredEvent.event_id);
      list.sort((a, b) => {
        const aDup = a.poster_url === featuredEvent.poster_url ? 1 : 0;
        const bDup = b.poster_url === featuredEvent.poster_url ? 1 : 0;
        return aDup - bDup;
      });
    }
    switch (sortBy) {
      case 'price_asc':
        list.sort((a, b) => a.min_price - b.min_price);
        break;
      case 'price_desc':
        list.sort((a, b) => b.min_price - a.min_price);
        break;
      case 'rating':
        list.sort((a, b) => b.avg_rating - a.avg_rating);
        break;
      case 'scarcity':
        list.sort((a, b) => a.seats_left - b.seats_left);
        break;
      default:
        break;
    }
    return list;
  }, [events, onlySaved, savedEventIds, sortBy, showHero, viewMode, featuredEvent]);

  const heroTotalSeats = featuredEvent ? featuredEvent.sold_seats + featuredEvent.seats_left : 202;
  const heroSoldPct = featuredEvent ? Math.round((featuredEvent.sold_seats / Math.max(heroTotalSeats, 1)) * 100) : 0;

  return (
    <main className="max-w-[1360px] mx-auto px-4 sm:px-6 pt-6 sm:pt-8 pb-20">
      {/* Mobile Search */}
      <div className="md:hidden mb-6 relative">
        <Search className="w-4 h-4 text-zinc-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
        <input
          type="text"
          value={searchQuery}
          onChange={(e) => onSearchChange(e.target.value)}
          placeholder="Search artists, shows, or venues"
          className="w-full h-10 pl-10 pr-4 rounded-md bg-zinc-900 border border-zinc-800 text-sm text-white placeholder:text-zinc-500 focus:border-zinc-500 focus:outline-none"
        />
      </div>

      {/* Editorial Split Hero — Bold Type Left, Unobstructed Poster Right */}
      {showHero && featuredEvent && (
        <section className="grid grid-cols-1 lg:grid-cols-[1.1fr_1fr] gap-8 lg:gap-12 items-center pb-12 mb-10 border-b border-zinc-800/90">
          <div className="flex flex-col items-start">
            <div className="text-sm font-medium text-[#FF2E54] mb-3">
              {parseEventDateBadge(featuredEvent.event_date).formatted}
            </div>

            <h1 className="font-display font-extrabold text-3xl sm:text-5xl lg:text-[52px] leading-[1.06] tracking-[-0.03em] text-white mb-5">
              {featuredEvent.title}
            </h1>

            <p className="text-sm sm:text-base text-zinc-400 leading-relaxed max-w-xl mb-7">
              {featuredEvent.description}
            </p>

            <div className="flex flex-wrap items-center gap-x-8 gap-y-3 text-sm text-zinc-300 mb-8 pb-6 border-b border-zinc-800/80 w-full">
              <div>
                <div className="text-xs text-zinc-500 mb-0.5">{t('venue')}</div>
                <div className="font-semibold text-white">{featuredEvent.venue_name}</div>
              </div>
              <div>
                <div className="text-xs text-zinc-500 mb-0.5">{t('ticketsFrom')}</div>
                <div className="font-semibold text-white tabular-nums">{formatUZS(featuredEvent.min_price)}</div>
              </div>
              <div>
                <div className="text-xs text-zinc-500 mb-0.5">{t('availability')}</div>
                <div className="font-semibold text-emerald-400 tabular-nums">
                  {featuredEvent.seats_left} {t('seatsRemaining')}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <button
                onClick={() => onOpenEvent(featuredEvent.event_id)}
                className="px-7 py-3 rounded-md bg-[#FF2E54] hover:bg-[#E11D48] text-white font-semibold text-sm transition-colors"
              >
                {t('getTickets')}
              </button>
              <button
                onClick={() => onToggleSave(featuredEvent.event_id)}
                className="inline-flex items-center gap-2 px-4 py-3 rounded-md border border-zinc-800 hover:border-zinc-600 bg-zinc-900/70 text-zinc-200 text-sm font-medium transition-colors"
              >
                <Heart
                  className={`w-4 h-4 ${
                    savedEventIds.includes(featuredEvent.event_id) ? 'fill-[#FF2E54] text-[#FF2E54]' : 'text-zinc-400'
                  }`}
                />
                <span>{savedEventIds.includes(featuredEvent.event_id) ? t('saved') : t('save')}</span>
              </button>
            </div>
          </div>

          <div
            onClick={() => onOpenEvent(featuredEvent.event_id)}
            className="cursor-pointer group"
          >
            <div className="aspect-[16/10] rounded-lg overflow-hidden bg-zinc-900 border border-zinc-800/80">
              <img
                src={featuredEvent.poster_url}
                alt={featuredEvent.title}
                className="w-full h-full object-cover group-hover:scale-[1.02] transition-transform duration-500"
              />
            </div>
            <div className="mt-3 flex items-center justify-between gap-4 text-xs text-zinc-500 tabular-nums">
              <span>{featuredEvent.venue_name}, {featuredEvent.venue_district}</span>
              <div className="flex items-center gap-2.5 shrink-0">
                <div className="w-24 h-1.5 rounded-full bg-zinc-800 overflow-hidden">
                  <div className="h-full bg-[#FF2E54]" style={{ width: `${heroSoldPct}%` }} />
                </div>
                <span className="text-zinc-300 font-medium">{heroSoldPct}% {t('soldPct')}</span>
              </div>
            </div>
          </div>
        </section>
      )}

      {/* Minimal Underline Filter Bar — Zero Bloated Pill Bubbles */}
      <section
        id="event-catalog-top"
        className="scroll-mt-20 flex flex-col xl:flex-row xl:items-center justify-between gap-3 border-b border-zinc-800/90 mb-8"
      >
        <div className="flex items-center gap-4 overflow-x-auto no-scrollbar -mb-px">
          <button
            onClick={() => {
              onSelectCategory('all');
              setOnlySaved(false);
            }}
            className={`pb-3.5 text-[13px] font-semibold whitespace-nowrap shrink-0 border-b-2 transition-colors ${
              selectedCategory === 'all' && !onlySaved
                ? 'border-white text-white'
                : 'border-transparent text-zinc-500 hover:text-zinc-200'
            }`}
          >
            {t('allEvents')}
          </button>
          {categories.map((cat) => {
            const active = selectedCategory === cat.slug && !onlySaved;
            return (
              <button
                key={cat.category_id}
                onClick={() => {
                  onSelectCategory(cat.slug);
                  setOnlySaved(false);
                }}
                className={`pb-3.5 text-[13px] font-medium whitespace-nowrap shrink-0 border-b-2 transition-colors ${
                  active
                    ? 'border-white text-white font-semibold'
                    : 'border-transparent text-zinc-500 hover:text-zinc-200'
                }`}
              >
                {catName(cat.slug, cat.name)}
              </button>
            );
          })}
          <button
            onClick={() => setOnlySaved((v) => !v)}
            className={`pb-3.5 inline-flex items-center gap-1.5 text-[13px] font-medium whitespace-nowrap shrink-0 border-b-2 transition-colors ${
              onlySaved
                ? 'border-[#FF2E54] text-white font-semibold'
                : 'border-transparent text-zinc-500 hover:text-zinc-200'
            }`}
          >
            <Heart className={`w-3.5 h-3.5 ${onlySaved ? 'fill-[#FF2E54] text-[#FF2E54]' : ''}`} />
            <span>{t('saved')} ({savedEventIds.length})</span>
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2 pb-3 xl:pb-2 shrink-0">
          <div className="inline-flex items-center gap-1.5 bg-zinc-900 border border-zinc-800 rounded-md pl-2.5 pr-1.5 h-8">
            <SlidersHorizontal className="w-3.5 h-3.5 text-zinc-500 shrink-0" />
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as SortKey)}
              aria-label="Sort events"
              className="bg-transparent text-xs font-medium text-zinc-200 focus:outline-none cursor-pointer max-w-[115px]"
            >
              <option value="featured">{t('sortFeatured')}</option>
              <option value="price_asc">{t('sortPriceAsc')}</option>
              <option value="price_desc">{t('sortPriceDesc')}</option>
              <option value="rating">{t('sortRating')}</option>
              <option value="scarcity">{t('sortScarcity')}</option>
            </select>
          </div>

          <select
            value={selectedVenueId ?? ''}
            onChange={(e) => onSelectVenueId(e.target.value ? Number(e.target.value) : null)}
            aria-label="Filter by venue"
            className="h-8 px-2.5 rounded-md bg-zinc-900 border border-zinc-800 text-xs font-medium text-zinc-200 hover:border-zinc-600 focus:outline-none cursor-pointer max-w-[135px]"
          >
            <option value="">{t('allVenues')}</option>
            {venues.map((v) => (
              <option key={v.venue_id} value={v.venue_id}>
                {v.name}
              </option>
            ))}
          </select>

          <div className="inline-flex rounded-md border border-zinc-800 bg-zinc-900 p-0.5 text-xs font-medium">
            <button
              onClick={() => setViewMode('grid')}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded transition-colors ${
                viewMode === 'grid' ? 'bg-zinc-100 text-zinc-950 font-semibold' : 'text-zinc-400 hover:text-white'
              }`}
            >
              <LayoutGrid className="w-3.5 h-3.5" />
              <span>{t('grid')}</span>
            </button>
            <button
              onClick={() => setViewMode('calendar')}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded transition-colors ${
                viewMode === 'calendar' ? 'bg-zinc-100 text-zinc-950 font-semibold' : 'text-zinc-400 hover:text-white'
              }`}
            >
              <Calendar className="w-3.5 h-3.5" />
              <span>{t('calendar')}</span>
            </button>
            <button
              onClick={() => {
                setViewMode('resale');
                loadResale();
              }}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded transition-colors ${
                viewMode === 'resale' ? 'bg-purple-500 text-white font-semibold' : 'text-purple-300 hover:text-white'
              }`}
            >
              <Repeat className="w-3.5 h-3.5" />
              <span>{t('resale')} ({resaleList.length})</span>
            </button>
          </div>
        </div>
      </section>

      {/* Section Title */}
      <div className="flex items-baseline justify-between gap-3 mb-6">
        <h2 className="font-display font-bold text-2xl tracking-tight text-white">
          {onlySaved
            ? `${visibleEvents.length} ${t('savedShows')}`
            : selectedVenueId
            ? venues.find((v) => v.venue_id === selectedVenueId)?.name || 'Selected Venue'
            : `${events.length} ${t('showsOnSale')}`}
        </h2>
        {(selectedVenueId || selectedCategory !== 'all' || searchQuery || onlySaved) && (
          <button
            onClick={() => {
              onSearchChange('');
              onSelectCategory('all');
              onSelectVenueId(null);
              setOnlySaved(false);
            }}
            className="text-xs font-medium text-zinc-400 hover:text-white"
          >
            {t('clearFilters')}
          </button>
        )}
      </div>

      {/* Borderless Editorial Event Grid OR Dark Calendar OR Verified Fan-to-Fan Resale Exchange */}
      {viewMode === 'resale' ? (
        <section className="mb-20">
          <div className="flex flex-wrap items-center justify-between gap-3 mb-5 p-4 rounded-lg bg-[#121216] border border-purple-500/30">
            <div className="flex items-center gap-3">
              <ShieldCheck className="w-5 h-5 text-purple-400 shrink-0" />
              <div>
                <div className="text-sm font-bold text-white">{t('verifiedResaleTitle')}</div>
                <div className="text-xs text-zinc-400">
                  {t('verifiedResaleSub')}
                </div>
              </div>
            </div>
            {resaleNotice && resaleNotice.type === 'ok' && (
              <button
                onClick={onGoMyTickets}
                className="px-3.5 py-1.5 rounded bg-white text-zinc-950 text-xs font-semibold"
              >
                Open My Tickets
              </button>
            )}
          </div>

          {resaleNotice && (
            <div
              className={`mb-5 p-3.5 rounded-md border text-xs flex items-center gap-2 ${
                resaleNotice.type === 'ok'
                  ? 'bg-emerald-950/50 border-emerald-800 text-emerald-200'
                  : 'bg-rose-950/60 border-rose-800 text-rose-200'
              }`}
            >
              {resaleNotice.type === 'ok' ? (
                <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
              ) : (
                <AlertTriangle className="w-4 h-4 text-[#FF2E54] shrink-0" />
              )}
              <span>{resaleNotice.text}</span>
            </div>
          )}

          {resaleList.length === 0 ? (
            <div className="rounded-lg border border-zinc-800 bg-[#121216] p-10 text-center text-sm text-zinc-400">
              No active resale listings right now.
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
              {resaleList.map((r) => {
                const isMine = user?.user_id === r.seller_id;
                const diffPct = Math.round(((r.asking_price - r.original_price) / Math.max(r.original_price, 1)) * 100);
                return (
                  <div key={r.listing_id} className="bg-[#121216] rounded-lg border border-zinc-800 hover:border-purple-500/60 overflow-hidden flex flex-col transition-colors">
                    <div className="flex gap-3.5 p-4">
                      <img
                        src={r.poster_url}
                        alt={r.event_title}
                        onClick={() => onOpenEvent(r.event_id)}
                        className="w-20 h-20 rounded object-cover cursor-pointer shrink-0 bg-zinc-900"
                      />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center justify-between gap-2 mb-1">
                          <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-purple-500/20 text-purple-300 border border-purple-500/40">
                            VERIFIED RESALE
                          </span>
                          <span className={`text-[11px] font-mono font-semibold ${diffPct <= 0 ? 'text-emerald-400' : 'text-zinc-400'}`}>
                            {diffPct <= 0 ? `${diffPct}% face` : `+${diffPct}%`}
                          </span>
                        </div>
                        <h3
                          onClick={() => onOpenEvent(r.event_id)}
                          className="font-display font-bold text-sm text-white hover:text-purple-300 cursor-pointer line-clamp-2"
                        >
                          {r.event_title}
                        </h3>
                        <p className="text-xs text-zinc-400 mt-1 truncate">
                          {r.section_name} — Row {r.row_label}, Seat #{r.seat_number}
                        </p>
                      </div>
                    </div>
                    <div className="px-4 py-3 border-t border-zinc-800/90 bg-zinc-950/60 mt-auto flex items-center justify-between gap-3">
                      <div>
                        <div className="text-[11px] text-zinc-500">{t('seller')}: {r.seller_name}</div>
                        <div className="font-display font-bold text-base text-white tabular-nums">
                          {formatUZS(r.asking_price)}
                        </div>
                      </div>
                      <button
                        disabled={isMine || buyingResaleId !== null}
                        onClick={() => handleBuyResale(r)}
                        className="px-4 py-2 rounded-md bg-purple-600 hover:bg-purple-500 disabled:bg-zinc-800 disabled:text-zinc-500 text-white text-xs font-semibold transition-colors"
                      >
                        {isMine ? t('yourListing') : buyingResaleId === r.listing_id ? '...' : t('buyResale')}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      ) : viewMode === 'calendar' ? (
        <EventCalendarView
          events={visibleEvents}
          savedEventIds={savedEventIds}
          onToggleSave={onToggleSave}
          onOpenEvent={onOpenEvent}
        />
      ) : loading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-x-6 gap-y-10">
          {[1, 2, 3, 4, 5, 6].map((i) => (
            <div key={i} className="animate-pulse">
              <div className="aspect-[16/10] rounded-lg bg-zinc-900" />
              <div className="mt-3 h-4 bg-zinc-900 rounded w-3/4" />
              <div className="mt-2 h-3 bg-zinc-900 rounded w-1/2" />
            </div>
          ))}
        </div>
      ) : visibleEvents.length === 0 ? (
        <div className="rounded-lg border border-zinc-800 bg-[#121216] p-12 text-center mb-16">
          <p className="text-base font-semibold text-white">No matching shows found</p>
          <p className="text-sm text-zinc-500 mt-1">Clear filters or pick another Tashkent venue.</p>
          <button
            onClick={() => {
              onSearchChange('');
              onSelectCategory('all');
              onSelectVenueId(null);
              setOnlySaved(false);
            }}
            className="mt-4 px-4 py-2 rounded-md bg-white text-zinc-950 text-sm font-semibold hover:bg-zinc-200"
          >
            Show all events
          </button>
        </div>
      ) : (
        <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-x-6 gap-y-10 mb-20">
          {visibleEvents.map((ev) => {
            const badge = parseEventDateBadge(ev.event_date);
            const lowStock = ev.seats_left <= 55;
            const isSaved = savedEventIds.includes(ev.event_id);
            const isSamePosterAsHero = Boolean(
              featuredEvent && ev.event_id !== featuredEvent.event_id && ev.poster_url === featuredEvent.poster_url
            );
            return (
              <article
                key={ev.event_id}
                onClick={() => onOpenEvent(ev.event_id)}
                className="group cursor-pointer flex flex-col"
              >
                <div className="relative aspect-[16/10] rounded-lg bg-zinc-900 overflow-hidden border border-zinc-800/80 mb-3.5">
                  <img
                    src={ev.poster_url}
                    alt={ev.title}
                    className={`w-full h-full object-cover transition-transform duration-500 ${
                      isSamePosterAsHero
                        ? 'object-right-top scale-[1.24] group-hover:scale-[1.29] contrast-105'
                        : 'group-hover:scale-[1.03]'
                    }`}
                  />
                  {/* Stark Minimal Date Tag */}
                  <div className="absolute top-3 left-3 bg-[#09090B]/90 border border-zinc-700/80 rounded px-2 py-1 text-center min-w-[44px]">
                    <div className="text-[10px] font-bold tracking-wider text-zinc-400 leading-none">
                      {badge.month}
                    </div>
                    <div className="text-base font-extrabold text-white leading-tight tabular-nums">
                      {badge.day}
                    </div>
                  </div>

                  {/* Sold-Out or Resale Pill */}
                  {(ev.status === 'SOLD_OUT' || ev.seats_left === 0) && (
                    <span className="absolute bottom-3 right-3 px-2 py-0.5 rounded bg-[#FF2E54] text-white text-[10px] font-extrabold uppercase tracking-wider">
                      SOLD OUT
                    </span>
                  )}
                  {(ev.resale_count ?? 0) > 0 && (
                    <span className="absolute bottom-3 left-3 px-2 py-0.5 rounded bg-purple-600/90 text-white text-[10px] font-bold tracking-wide inline-flex items-center gap-1">
                      <Repeat className="w-2.5 h-2.5" />
                      {ev.resale_count} {t('resale')}
                    </span>
                  )}

                  {/* Minimal Heart Button */}
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      onToggleSave(ev.event_id);
                    }}
                    className="absolute top-3 right-3 w-8 h-8 rounded bg-[#09090B]/85 hover:bg-[#09090B] border border-zinc-700/80 flex items-center justify-center transition-colors"
                    aria-label="Save event"
                  >
                    <Heart className={`w-4 h-4 ${isSaved ? 'fill-[#FF2E54] text-[#FF2E54]' : 'text-zinc-300'}`} />
                  </button>
                </div>

                <div className="flex items-center justify-between gap-2 text-xs text-zinc-500 mb-1">
                  <span>{catName(ev.category_slug, ev.category_name)}</span>
                  <span className="tabular-nums">{badge.time}</span>
                </div>

                <h3 className="font-display font-bold text-[17px] leading-snug text-white group-hover:text-[#FF2E54] transition-colors line-clamp-2">
                  {ev.title}
                </h3>

                <p className="text-xs text-zinc-400 mt-1 flex items-center gap-1.5 truncate">
                  <MapPin className="w-3.5 h-3.5 text-zinc-500 shrink-0" />
                  <span className="truncate">{ev.venue_name}</span>
                </p>

                <div className="mt-3 pt-3 border-t border-zinc-800/80 flex items-baseline justify-between gap-2 tabular-nums">
                  <span className="text-sm font-bold text-white">{t('fromPrice')} {formatUZS(ev.min_price)}</span>
                  <span className={`text-xs font-medium ${lowStock ? 'text-[#FF2E54]' : 'text-zinc-500'}`}>
                    {ev.status === 'SOLD_OUT' || ev.seats_left === 0
                      ? 'Sold out · Waitlist'
                      : `${ev.seats_left} ${t('seatsLeft')}`}
                  </span>
                </div>
              </article>
            );
          })}
        </section>
      )}

      {/* Tashkent Venues — Dark GPS Map + Clean Directory Table */}
      <section className="pt-12 border-t border-zinc-800/90">
        <div className="flex items-baseline justify-between gap-4 mb-6">
          <h2 className="font-display font-bold text-2xl tracking-tight text-white">
            {t('venuesAcrossTashkent')}
          </h2>
          {selectedVenueId && (
            <button
              onClick={() => onSelectVenueId(null)}
              className="text-xs font-medium text-[#FF2E54] hover:underline"
            >
              {t('showAllVenues')}
            </button>
          )}
        </div>

        <TashkentVenuesMap
          venues={venues}
          selectedVenueId={selectedVenueId}
          onSelectVenueId={onSelectVenueId}
        />
      </section>
    </main>
  );
};
