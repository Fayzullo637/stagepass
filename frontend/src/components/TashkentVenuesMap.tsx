import React, { useEffect, useRef, useState } from 'react';
import * as maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import { MapPin, RotateCcw } from 'lucide-react';
import type { Venue } from '../types';

maplibregl.setWorkerUrl('/maplibre-gl-worker.mjs');

interface TashkentVenuesMapProps {
  venues: Venue[];
  selectedVenueId: number | null;
  onSelectVenueId: (id: number | null) => void;
}

const VENUE_STYLE_LABEL: Record<string, string> = {
  STADIUM: 'Football Stadium',
  THEATER: 'Opera House',
  ARENA: 'Arena',
  PALACE: 'Concert Hall',
  AMPHITHEATER: 'Amphitheater',
};

export const TashkentVenuesMap: React.FC<TashkentVenuesMapProps> = ({
  venues,
  selectedVenueId,
  onSelectVenueId,
}) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const boundsRef = useRef<maplibregl.LngLatBounds | null>(null);
  const markersRef = useRef<Map<number, { marker: maplibregl.Marker; el: HTMLButtonElement }>>(new Map());
  const userInteractedRef = useRef(false);
  const [focusedVenueId, setFocusedVenueId] = useState<number | null>(selectedVenueId || venues[0]?.venue_id || null);

  const resetCityView = () => {
    if (mapRef.current && boundsRef.current) {
      mapRef.current.fitBounds(boundsRef.current, {
        padding: { top: 64, right: 90, bottom: 135, left: 95 },
        maxZoom: 12.4,
        duration: 600,
      });
    }
  };

  const scrollToCatalog = () => {
    setTimeout(() => {
      document.getElementById('event-catalog-top')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 60);
  };

  useEffect(() => {
    if (selectedVenueId) {
      setFocusedVenueId(selectedVenueId);
    } else if (!focusedVenueId && venues.length > 0) {
      setFocusedVenueId(venues[0].venue_id);
    }
  }, [selectedVenueId, venues]);

  useEffect(() => {
    if (!containerRef.current || venues.length === 0) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: {
        version: 8,
        sources: {
          osm: {
            type: 'raster',
            tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
            tileSize: 256,
            attribution: '© OpenStreetMap contributors',
          },
        },
        layers: [
          {
            id: 'osm-dark',
            type: 'raster',
            source: 'osm',
            minzoom: 0,
            maxzoom: 19,
            paint: {
              'raster-saturation': -0.75,
              'raster-brightness-max': 0.52,
              'raster-contrast': 0.18,
            },
          },
        ],
      },
      center: [69.248, 41.302],
      zoom: 11.7,
      attributionControl: false,
    });

    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
    map.on('error', () => {});

    mapRef.current = map;

    const bounds = new maplibregl.LngLatBounds();
    venues.forEach((v) => {
      bounds.extend([v.longitude, v.latitude]);
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className =
        'flex items-center gap-1.5 px-2.5 py-1 rounded shadow-lg border text-[11px] font-semibold transition-transform hover:scale-105 cursor-pointer whitespace-nowrap';
      const shortName = v.name.startsWith('Alisher') ? 'Navoi Theatre' : v.name.split(' ').slice(0, 2).join(' ');
      btn.innerHTML = `<span style="width:7px;height:7px;border-radius:9999px;background:#FF2E54;display:inline-block;flex-shrink:0;"></span><span>${shortName}</span>`;
      btn.style.backgroundColor = '#121216';
      btn.style.color = '#FAFAFA';
      btn.style.borderColor = '#3F3F46';

      btn.addEventListener('click', (ev) => {
        ev.stopPropagation();
        userInteractedRef.current = true;
        setFocusedVenueId(v.venue_id);
        map.flyTo({ center: [v.longitude, v.latitude], zoom: 13.5, duration: 650 });
      });

      const anchorMap: Record<string, maplibregl.PositionAnchor> = {
        'VEN-HUMO': 'right',
        'VEN-NAVOI': 'left',
        'VEN-MAGIC': 'top-right',
        'VEN-TURK': 'bottom',
        'VEN-MILLIY': 'bottom',
      };
      const offsetMap: Record<string, [number, number]> = {
        'VEN-HUMO': [-6, -2],
        'VEN-NAVOI': [8, 2],
        'VEN-MAGIC': [-4, 6],
        'VEN-TURK': [0, -4],
        'VEN-MILLIY': [0, -4],
      };
      const anchor = anchorMap[v.venue_code] || 'bottom';
      const offset = offsetMap[v.venue_code] || [0, 0];
      btn.addEventListener('mouseenter', () => {
        btn.style.zIndex = '30';
      });
      btn.addEventListener('mouseleave', () => {
        btn.style.zIndex = v.venue_id === focusedVenueId ? '20' : '5';
      });
      const marker = new maplibregl.Marker({ element: btn, anchor, offset })
        .setLngLat([v.longitude, v.latitude])
        .addTo(map);

      markersRef.current.set(v.venue_id, { marker, el: btn });
    });

    boundsRef.current = bounds;
    map.fitBounds(bounds, { padding: { top: 64, right: 90, bottom: 135, left: 95 }, maxZoom: 12.4, duration: 0 });

    return () => {
      markersRef.current.forEach(({ marker }) => marker.remove());
      markersRef.current.clear();
      map.remove();
      mapRef.current = null;
    };
  }, [venues]);

  useEffect(() => {
    markersRef.current.forEach(({ el }, vid) => {
      const isFocused = vid === focusedVenueId;
      el.style.backgroundColor = isFocused ? '#FF2E54' : '#121216';
      el.style.borderColor = isFocused ? '#FFFFFF' : '#3F3F46';
      el.style.zIndex = isFocused ? '20' : '5';
      const dot = el.querySelector('span') as HTMLElement | null;
      if (dot) dot.style.background = isFocused ? '#FFFFFF' : '#FF2E54';
    });

    const target = venues.find((v) => v.venue_id === focusedVenueId);
    if (target && mapRef.current && userInteractedRef.current) {
      mapRef.current.flyTo({ center: [target.longitude, target.latitude], zoom: 13.4, duration: 650 });
    }
  }, [focusedVenueId, venues]);

  const focusedVenue = venues.find((v) => v.venue_id === focusedVenueId) || venues[0];

  return (
    <div className="grid grid-cols-1 lg:grid-cols-[1.5fr_1fr] gap-6 items-stretch">
      {/* LEFT: Dark-Tinted Interactive Tashkent GPS Map */}
      <div className="relative rounded-lg overflow-hidden border border-zinc-800 bg-zinc-950 min-h-[380px]">
        <div ref={containerRef} className="w-full h-full min-h-[380px]" />

        <div className="absolute top-3 left-3 z-10 flex items-center gap-2">
          <button
            type="button"
            onClick={resetCityView}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-[#121216]/95 hover:bg-zinc-900 border border-zinc-700 text-xs font-semibold text-zinc-200"
            title="Show all 5 Tashkent venues"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <span>Reset Map</span>
          </button>
        </div>

        {/* Bottom-Right Info Panel — Completely Clear of All 5 Pins */}
        {focusedVenue && (
          <div className="absolute bottom-3 left-3 right-3 sm:left-auto sm:w-[320px] z-10 bg-[#121216]/95 border border-zinc-700/90 rounded-lg p-3.5 shadow-2xl">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="font-display font-bold text-sm text-white truncate">
                  {focusedVenue.name}
                </div>
                <div className="text-xs text-zinc-400 flex items-center gap-1 mt-0.5 truncate">
                  <MapPin className="w-3 h-3 text-zinc-500 shrink-0" />
                  <span>{focusedVenue.address}</span>
                </div>
              </div>
              <span className="text-[11px] font-semibold text-emerald-400 shrink-0 tabular-nums">
                {focusedVenue.active_events || 0} live
              </span>
            </div>
            <div className="mt-3 pt-2.5 border-t border-zinc-800 flex items-center justify-between gap-2">
              <span className="text-[11px] font-mono text-zinc-500 tabular-nums">
                {focusedVenue.latitude.toFixed(4)}°N, {focusedVenue.longitude.toFixed(4)}°E
              </span>
              <button
                onClick={() => {
                  const nextId = selectedVenueId === focusedVenue.venue_id ? null : focusedVenue.venue_id;
                  onSelectVenueId(nextId);
                  if (nextId) scrollToCatalog();
                }}
                className="px-3 py-1 rounded bg-white hover:bg-zinc-200 text-zinc-950 text-xs font-semibold transition-colors"
              >
                {selectedVenueId === focusedVenue.venue_id ? 'Clear Filter' : 'See Shows'}
              </button>
            </div>
          </div>
        )}
      </div>

      {/* RIGHT: Clean Hairline Directory List (Zero Rounded-Card Stack!) */}
      <div className="border-t border-b border-zinc-800/90 divide-y divide-zinc-800/80 flex flex-col justify-between">
        {venues.map((v) => {
          const isFocused = focusedVenueId === v.venue_id;
          const isFiltered = selectedVenueId === v.venue_id;
          return (
            <button
              key={v.venue_id}
              onClick={() => {
                userInteractedRef.current = true;
                setFocusedVenueId(v.venue_id);
                const nextId = isFiltered ? null : v.venue_id;
                onSelectVenueId(nextId);
                if (nextId) scrollToCatalog();
              }}
              className={`w-full text-left px-3.5 py-4 transition-colors flex items-center justify-between gap-3 ${
                isFiltered
                  ? 'bg-zinc-900 border-l-2 border-l-[#FF2E54]'
                  : isFocused
                  ? 'bg-zinc-900/50 border-l-2 border-l-zinc-400'
                  : 'hover:bg-zinc-900/40 border-l-2 border-l-transparent'
              }`}
            >
              <div className="min-w-0">
                <div className="font-display font-bold text-sm text-white truncate">{v.name}</div>
                <div className="text-xs text-zinc-500 truncate mt-0.5">
                  {v.district}, {VENUE_STYLE_LABEL[v.venue_type]}
                </div>
              </div>
              <div className="text-right shrink-0 tabular-nums">
                <div className="text-xs font-semibold text-zinc-200">
                  {v.active_events || 0} {v.active_events === 1 ? 'show' : 'shows'}
                </div>
                <div className="text-[11px] text-zinc-500 mt-0.5">{v.mapped_seats} seats</div>
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
};
