/** Real U.S. public schools (NCES 2024-25), loaded by location from /data. */

export type Level = "E" | "M" | "H";

export const LEVEL_NAMES: Record<Level, string> = { E: "Elementary", M: "Middle", H: "High" };

export interface School {
  readonly id: string;
  readonly name: string;
  readonly level: Level;
  readonly street: string;
  readonly city: string;
  readonly state: string;
  readonly zip: string;
  readonly phone: string;
  readonly web: string;
  readonly lat: number;
  readonly lon: number;
  readonly students: number;
  readonly lowIncome: number;
  readonly district: string;
  readonly miles: number;
}

export interface Place {
  readonly label: string;
  readonly lat: number;
  readonly lon: number;
}

type Row = [string, string, Level, string, string, string, string, string, string, number, number, number, number, string];
type PlaceRow = [string, number, number, number];

export function milesBetween(aLat: number, aLon: number, bLat: number, bLon: number): number {
  const rad = Math.PI / 180;
  const dLat = (bLat - aLat) * rad;
  const dLon = (bLon - aLon) * rad;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(aLat * rad) * Math.cos(bLat * rad) * Math.sin(dLon / 2) ** 2;
  return 3958.8 * 2 * Math.asin(Math.sqrt(h));
}

const cellCache = new Map<string, Promise<Row[]>>();

function loadCell(key: string): Promise<Row[]> {
  let p = cellCache.get(key);
  if (!p) {
    p = fetch(`/data/cells/${key}.json`).then((r) => (r.ok ? (r.json() as Promise<Row[]>) : []), () => []);
    cellCache.set(key, p);
  }
  return p;
}

/** Every school within `radius` miles of the place, nearest first. */
export async function schoolsNear(place: Place, radius: number): Promise<School[]> {
  const dLat = radius / 69;
  const dLon = radius / (69 * Math.max(0.2, Math.cos((place.lat * Math.PI) / 180)));
  const keys: string[] = [];
  for (let a = Math.floor(place.lat - dLat); a <= Math.floor(place.lat + dLat); a++) {
    for (let b = Math.floor(place.lon - dLon); b <= Math.floor(place.lon + dLon); b++) keys.push(`${a}_${b}`);
  }
  const rows = (await Promise.all(keys.map(loadCell))).flat();
  return rows
    .map(([id, name, level, street, city, state, zip, phone, web, lat, lon, students, lowIncome, district]) => ({
      id, name, level, street, city, state, zip, phone, web, lat, lon, students, lowIncome, district,
      miles: milesBetween(place.lat, place.lon, lat, lon),
    }))
    .filter((s) => s.miles <= radius)
    .sort((a, b) => a.miles - b.miles);
}

let placesPromise: Promise<Place[]> | null = null;

export function loadPlaces(): Promise<Place[]> {
  placesPromise ??= fetch("/data/places.json")
    .then((r) => r.json() as Promise<PlaceRow[]>)
    .then((rows) => rows.map(([label, lat, lon]) => ({ label, lat, lon })));
  return placesPromise;
}

export function searchPlaces(places: readonly Place[], query: string, limit = 7): Place[] {
  const q = query.trim().toLowerCase();
  if (!q) return [];
  const starts: Place[] = [];
  const contains: Place[] = [];
  for (const p of places) {
    const l = p.label.toLowerCase();
    if (l.startsWith(q)) starts.push(p);
    else if (q.length > 2 && l.includes(q)) contains.push(p);
    if (starts.length >= limit) break;
  }
  return [...starts, ...contains].slice(0, limit);
}

export function nearestPlace(places: readonly Place[], lat: number, lon: number): Place | null {
  let best: Place | null = null;
  let bestD = Infinity;
  for (const p of places) {
    if (/^\d/.test(p.label)) continue; // prefer a city name over a ZIP
    const d = milesBetween(lat, lon, p.lat, p.lon);
    if (d < bestD) {
      bestD = d;
      best = p;
    }
  }
  return best;
}

export function pct(part: number, whole: number): number {
  return whole > 0 ? Math.round((100 * part) / whole) : 0;
}
