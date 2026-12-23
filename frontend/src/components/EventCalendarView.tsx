import React, { useMemo, useState, useEffect } from 'react';
import { ChevronLeft, ChevronRight, MapPin, Heart } from 'lucide-react';
import type { EventCatalogItem } from '../types';
import { formatUZS, parseEventDateBadge } from '../api';

interface EventCalendarViewProps {
  events: EventCatalogItem[];
  savedEventIds: number[];
  onToggleSave: (eventId: number) => Promise<void>;
  onOpenEvent: (eventId: number) => void;
}

const MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];
const SHORT_MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

function toDateKey(y: number, m0: number, d: number): string {
  return `${y}-${String(m0 + 1).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
}

function formatReadableDate(isoDate: string): string {
  const [y, m, d] = isoDate.split('-').map(Number);
  if (!y || !m || !d) return isoDate;
  const dt = new Date(y, m - 1, d);
  const dow = dt.toLocaleDateString('en-US', { weekday: 'short' });
  return `${dow}, ${SHORT_MONTHS[m - 1]} ${d}, ${y}`;
}

function shortCalendarTitle(title: string): string {
  const base = title.split('—')[0].split(':')[0].trim();
  return base
    .replace('Tashkent Football Derby', 'Football Derby')
    .replace('Tashkent Late-Night Stand-Up Special', 'Stand-Up')
    .replace('Magic City Golden Hour Jazz Night', 'Jazz Night')
    .replace('New Year Eve Symphony Gala', 'NYE Symphony')
    .replace('Hans Zimmer Tribute', 'Hans Zimmer')
    .replace('Electronic Orchestra', 'Electro Orch');
}

export const EventCalendarView: React.FC<EventCalendarViewProps> = ({
  events,
  savedEventIds,
  onToggleSave,
  onOpenEvent,
}) => {
  const eventsByDate = useMemo(() => {
    const map = new Map<string, EventCatalogItem[]>();
    for (const ev of events) {
      const dateKey = ev.event_date.split(' ')[0];
      if (!map.has(dateKey)) map.set(dateKey, []);
      map.get(dateKey)!.push(ev);
    }
    return map;
  }, [events]);

  const earliestKey = useMemo(() => {
    const keys = Array.from(eventsByDate.keys()).sort();
    return keys[0] || '2026-12-26';
  }, [eventsByDate]);

  const [year, setYear] = useState(() => Number(earliestKey.split('-')[0]) || 2026);
  const [month, setMonth] = useState(() => (Number(earliestKey.split('-')[1]) || 12) - 1);
  const [selectedDate, setSelectedDate] = useState<string>(earliestKey);

  const activeMonths = useMemo(() => {
    const map = new Map<string, { y: number; m: number; ym: string; label: string; count: number }>();
    for (const ev of events) {
      const ym = ev.event_date.slice(0, 7);
      const [y, m] = ym.split('-').map(Number);
      if (!y || !m) continue;
      const existing = map.get(ym);
      if (existing) existing.count += 1;
      else map.set(ym, { y, m: m - 1, ym, label: `${SHORT_MONTHS[m - 1]} ${y}`, count: 1 });
    }
    return Array.from(map.values()).sort((a, b) => a.ym.localeCompare(b.ym));
  }, [events]);

  useEffect(() => {
    const prefix = `${year}-${String(month + 1).padStart(2, '0')}-`;
    const matchingKeys = Array.from(eventsByDate.keys())
      .filter((k) => k.startsWith(prefix))
      .sort();
    if (matchingKeys.length > 0 && !selectedDate.startsWith(prefix)) {
      setSelectedDate(matchingKeys[0]);
    }
  }, [year, month, eventsByDate]);

  const firstDay = new Date(year, month, 1);
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const startOffset = (firstDay.getDay() + 6) % 7;

  const cells: Array<{ day: number | null; key: string }> = [];
  for (let i = 0; i < startOffset; i++) cells.push({ day: null, key: `pad-${i}` });
  for (let d = 1; d <= daysInMonth; d++) cells.push({ day: d, key: toDateKey(year, month, d) });
  while (cells.length % 7 !== 0) cells.push({ day: null, key: `end-${cells.length}` });

  const prevMonth = () => {
    if (month === 0) {
      setYear((y) => y - 1);
      setMonth(11);
    } else setMonth((m) => m - 1);
  };
  const nextMonth = () => {
    if (month === 11) {
      setYear((y) => y + 1);
      setMonth(0);
    } else setMonth((m) => m + 1);
  };

  const jumpToNextAvailableEvent = () => {
    const allDates = Array.from(eventsByDate.keys()).sort();
    const next = allDates.find((d) => d >= selectedDate) || allDates[0];
    if (!next) return;
    const [y, m] = next.split('-').map(Number);
    setYear(y);
    setMonth(m - 1);
    setSelectedDate(next);
  };

  const selectedDayEvents = eventsByDate.get(selectedDate) || [];

  return (
    <section className="grid grid-cols-1 lg:grid-cols-[1.55fr_1fr] gap-6 mb-20 items-start">
      {/* LEFT: Dark Monthly Grid */}
      <div className="bg-[#121216] rounded-lg border border-zinc-800/90 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
          <div className="flex items-center gap-2">
            <h3 className="font-display font-bold text-lg text-white">
              {MONTHS[month]} {year}
            </h3>
            <div className="flex items-center gap-1 ml-2">
              <button
                onClick={prevMonth}
                className="w-8 h-8 rounded border border-zinc-800 hover:bg-zinc-800 flex items-center justify-center text-zinc-300"
                aria-label="Previous month"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
              <button
                onClick={nextMonth}
                className="w-8 h-8 rounded border border-zinc-800 hover:bg-zinc-800 flex items-center justify-center text-zinc-300"
                aria-label="Next month"
              >
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {activeMonths.map((jm) => {
              const active = year === jm.y && month === jm.m;
              return (
                <button
                  key={jm.ym}
                  onClick={() => {
                    setYear(jm.y);
                    setMonth(jm.m);
                  }}
                  className={`px-3 py-1 rounded text-xs font-semibold border transition-colors inline-flex items-center gap-1.5 ${
                    active
                      ? 'bg-white text-zinc-950 border-white'
                      : 'bg-zinc-900 text-zinc-400 border-zinc-800 hover:border-zinc-600 hover:text-white'
                  }`}
                >
                  <span>{jm.label}</span>
                  <span
                    className={`text-[10px] font-bold px-1.5 rounded tabular-nums ${
                      active ? 'bg-[#FF2E54] text-white' : 'bg-zinc-800 text-zinc-300'
                    }`}
                  >
                    {jm.count}
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        <div className="grid grid-cols-7 gap-1.5 mb-2">
          {WEEKDAYS.map((wd) => (
            <div key={wd} className="text-center text-[11px] font-semibold text-zinc-500 py-1">
              {wd}
            </div>
          ))}
        </div>

        <div className="grid grid-cols-7 gap-1.5">
          {cells.map((cell) => {
            if (!cell.day) {
              return <div key={cell.key} className="h-20 rounded bg-zinc-950/60" />;
            }
            const dayEvents = eventsByDate.get(cell.key) || [];
            const isSelected = selectedDate === cell.key;
            const hasEvents = dayEvents.length > 0;
            return (
              <button
                key={cell.key}
                onClick={() => setSelectedDate(cell.key)}
                className={`h-20 p-1.5 rounded border text-left flex flex-col justify-between transition-colors overflow-hidden ${
                  isSelected
                    ? 'bg-zinc-100 text-zinc-950 border-white'
                    : hasEvents
                    ? 'bg-zinc-900 border-zinc-700 hover:border-[#FF2E54] text-white'
                    : 'bg-zinc-950/80 border-zinc-800/70 hover:border-zinc-700 text-zinc-500'
                }`}
              >
                <div className="flex items-center justify-between w-full">
                  <span className={`text-xs font-bold tabular-nums ${isSelected ? 'text-zinc-950' : hasEvents ? 'text-white' : 'text-zinc-500'}`}>
                    {cell.day}
                  </span>
                  {hasEvents && (
                    <span className={`w-1.5 h-1.5 rounded-full ${isSelected ? 'bg-[#FF2E54]' : 'bg-[#FF2E54]'}`} />
                  )}
                </div>

                {hasEvents && (
                  <div className="space-y-0.5 w-full">
                    {dayEvents.slice(0, 2).map((ev) => (
                      <div
                        key={ev.event_id}
                        className={`text-[10px] font-semibold px-1.5 py-0.5 rounded leading-tight ${
                          isSelected ? 'bg-zinc-950 text-white' : 'bg-[#FF2E54]/15 text-rose-200 border border-[#FF2E54]/30'
                        }`}
                      >
                        <div className="truncate">{shortCalendarTitle(ev.title)}</div>
                        <div className={`text-[9px] font-normal tabular-nums ${isSelected ? 'text-zinc-400' : 'text-rose-300/80'}`}>
                          {parseEventDateBadge(ev.event_date).time}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </button>
            );
          })}
        </div>
      </div>

      {/* RIGHT: Selected Date Schedule */}
      <aside className="bg-[#121216] rounded-lg border border-zinc-800/90 p-5">
        <div className="text-xs font-semibold text-[#FF2E54] mb-1">
          {formatReadableDate(selectedDate)}
        </div>
        <h3 className="font-display font-bold text-lg text-white mb-4">
          {selectedDayEvents.length > 0
            ? `${selectedDayEvents.length} ${selectedDayEvents.length === 1 ? 'show' : 'shows'} scheduled`
            : 'No shows on this date'}
        </h3>

        {selectedDayEvents.length === 0 ? (
          <div className="p-6 rounded border border-dashed border-zinc-800 bg-zinc-950/60 text-center">
            <p className="text-sm text-zinc-400">Select a marked date to see live shows.</p>
            {events.length > 0 && (
              <button
                onClick={jumpToNextAvailableEvent}
                className="mt-4 px-4 py-2 rounded-md bg-white text-zinc-950 hover:bg-zinc-200 text-xs font-semibold"
              >
                Jump to Next Show
              </button>
            )}
          </div>
        ) : (
          <div className="space-y-4">
            {selectedDayEvents.map((ev) => {
              const saved = savedEventIds.includes(ev.event_id);
              return (
                <div key={ev.event_id} className="rounded-lg border border-zinc-800 overflow-hidden bg-zinc-950">
                  <div className="relative aspect-[16/9] bg-zinc-900">
                    <img src={ev.poster_url} alt={ev.title} className="w-full h-full object-cover" />
                    <button
                      onClick={() => onToggleSave(ev.event_id)}
                      className="absolute top-2.5 right-2.5 w-8 h-8 rounded bg-[#09090B]/85 border border-zinc-700 flex items-center justify-center"
                      aria-label="Save event"
                    >
                      <Heart className={`w-4 h-4 ${saved ? 'fill-[#FF2E54] text-[#FF2E54]' : 'text-zinc-300'}`} />
                    </button>
                  </div>
                  <div className="p-4">
                    <div className="text-xs text-zinc-400">
                      {ev.category_name} — {parseEventDateBadge(ev.event_date).time}
                    </div>
                    <h4 className="font-display font-bold text-base text-white mt-0.5">{ev.title}</h4>
                    <div className="text-xs text-zinc-500 mt-1 flex items-center gap-1">
                      <MapPin className="w-3.5 h-3.5 shrink-0" />
                      <span>{ev.venue_name}</span>
                    </div>
                    <div className="mt-4 pt-3 border-t border-zinc-800 flex items-center justify-between gap-2">
                      <div>
                        <div className="text-[11px] text-zinc-500">From</div>
                        <div className="font-bold text-sm text-white tabular-nums">{formatUZS(ev.min_price)}</div>
                      </div>
                      <button
                        onClick={() => onOpenEvent(ev.event_id)}
                        className="px-4 py-2 rounded-md bg-[#FF2E54] hover:bg-[#E11D48] text-white text-xs font-semibold"
                      >
                        Get Tickets
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </aside>
    </section>
  );
};
