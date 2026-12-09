"use client";

import { useEffect, useRef } from "react";
import type { Map as LeafletMap, LayerGroup } from "leaflet";
import "leaflet/dist/leaflet.css";
import type { Place, School } from "../lib/schools";
import { needRate } from "../lib/plan";

interface Props {
  readonly place: Place;
  readonly schools: readonly School[];
  readonly stops: readonly School[];
  readonly onPick?: (id: string) => void;
}

/** Low need = pale, high need = deep orange. */
function needColor(rate: number): string {
  const t = Math.max(0, Math.min(1, rate));
  const light = 88 - Math.round(t * 46);
  return `hsl(24, ${55 + Math.round(t * 35)}%, ${light}%)`;
}

export default function SchoolMap({ place, schools, stops, onPick }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<LeafletMap | null>(null);
  const layer = useRef<LayerGroup | null>(null);
  const L = useRef<typeof import("leaflet") | null>(null);

  useEffect(() => {
    let cancelled = false;
    import("leaflet").then((leaflet) => {
      if (cancelled || !box.current || map.current) return;
      L.current = leaflet;
      map.current = leaflet.map(box.current, { scrollWheelZoom: false, attributionControl: true });
      leaflet
        .tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
          maxZoom: 19,
          attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
        })
        .addTo(map.current);
      layer.current = leaflet.layerGroup().addTo(map.current);
      draw();
    });
    return () => {
      cancelled = true;
      map.current?.remove();
      map.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const draw = () => {
    const leaflet = L.current;
    const m = map.current;
    const group = layer.current;
    if (!leaflet || !m || !group) return;
    group.clearLayers();
    const order = new Map(stops.map((s, i) => [s.id, i + 1]));

    leaflet
      .circleMarker([place.lat, place.lon], { radius: 7, color: "#fff", weight: 3, fillColor: "#2563eb", fillOpacity: 1 })
      .bindTooltip("You")
      .addTo(group);

    for (const s of schools) {
      if (order.has(s.id)) continue;
      leaflet
        .circleMarker([s.lat, s.lon], { radius: 5, color: "#00000022", weight: 1, fillColor: needColor(needRate(s)), fillOpacity: 0.95 })
        .bindTooltip(`${s.name} · ${Math.round(needRate(s) * 100)}% low-income`)
        .on("click", () => onPick?.(s.id))
        .addTo(group);
    }
    for (const s of stops) {
      const n = order.get(s.id) ?? 0;
      leaflet
        .marker([s.lat, s.lon], {
          icon: leaflet.divIcon({ className: "stop-pin", html: `<span>${n}</span>`, iconSize: [30, 30], iconAnchor: [15, 15] }),
          zIndexOffset: 1000,
        })
        .bindTooltip(`${n}. ${s.name}`)
        .on("click", () => onPick?.(s.id))
        .addTo(group);
    }

    const pts: [number, number][] = [[place.lat, place.lon], ...stops.map((s) => [s.lat, s.lon] as [number, number])];
    if (pts.length > 1) m.fitBounds(leaflet.latLngBounds(pts).pad(0.25), { maxZoom: 14 });
    else m.setView([place.lat, place.lon], 12);
  };

  useEffect(draw); // redraw whenever props change

  return <div ref={box} className="map" role="img" aria-label="Map of nearby schools and your drop-off stops" />;
}
