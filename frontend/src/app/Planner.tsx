"use client";

import dynamic from "next/dynamic";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { GIFTS, closestPlan, fmtAmount, makePlan, needRate, type Plan } from "../lib/plan";
import {
  LEVEL_NAMES,
  loadPlaces,
  nearestPlace,
  pct,
  schoolsNear,
  searchPlaces,
  type Level,
  type Place,
  type School,
} from "../lib/schools";

const SchoolMap = dynamic(() => import("./SchoolMap"), {
  ssr: false,
  loading: () => <div className="map map-loading" />,
});

const RADII = [5, 10, 25] as const;
const MAX_RADIUS = 25;
const EXAMPLES = ["Oakland, CA", "Houston, TX", "Chicago, IL"];
const fmt = new Intl.NumberFormat("en-US");

function LocationSearch({ onPick }: { onPick: (p: Place) => void }) {
  const id = useId();
  const [places, setPlaces] = useState<Place[]>([]);
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [locating, setLocating] = useState(false);
  const [error, setError] = useState("");
  const results = useMemo(() => searchPlaces(places, query), [places, query]);

  const ensure = () => {
    if (places.length === 0) loadPlaces().then(setPlaces, () => setError("Could not load places. Refresh and try again."));
  };
  const pick = (p: Place) => {
    setQuery(p.label);
    setOpen(false);
    setError("");
    onPick(p);
  };
  const locate = () => {
    if (!navigator.geolocation) {
      setError("Your browser can't share location. Type your city instead.");
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        const all = places.length ? places : await loadPlaces();
        setPlaces(all);
        const near = nearestPlace(all, pos.coords.latitude, pos.coords.longitude);
        setLocating(false);
        const place = { label: near ? `Near ${near.label}` : "Your location", lat: pos.coords.latitude, lon: pos.coords.longitude };
        setQuery(place.label);
        onPick(place);
      },
      () => {
        setLocating(false);
        setError("Location is off. Type your city or ZIP instead.");
      },
      { timeout: 10000 },
    );
  };
  const tryExample = async (label: string) => {
    const all = places.length ? places : await loadPlaces();
    setPlaces(all);
    const hit = all.find((p) => p.label === label);
    if (hit) pick(hit);
  };

  return (
    <div className="search">
      <div className="search-row">
        <div className="combo">
          <input
            id={`${id}-q`}
            role="combobox"
            aria-expanded={open && results.length > 0}
            aria-controls={`${id}-list`}
            aria-activedescendant={open && results[active] ? `${id}-opt-${active}` : undefined}
            aria-label="City or ZIP code"
            placeholder="City or ZIP, e.g. Oakland, CA"
            autoComplete="off"
            value={query}
            onFocus={() => {
              ensure();
              setOpen(true);
            }}
            onBlur={() => setTimeout(() => setOpen(false), 120)}
            onChange={(e) => {
              setQuery(e.target.value);
              setActive(0);
              setOpen(true);
            }}
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") setActive((a) => Math.min(a + 1, results.length - 1));
              else if (e.key === "ArrowUp") setActive((a) => Math.max(a - 1, 0));
              else if (e.key === "Enter" && results[active]) pick(results[active]);
              else if (e.key === "Escape") setOpen(false);
              else return;
              e.preventDefault();
            }}
          />
          {open && results.length > 0 && (
            <ul id={`${id}-list`} role="listbox" className="options">
              {results.map((p, i) => (
                <li
                  key={p.label}
                  id={`${id}-opt-${i}`}
                  role="option"
                  aria-selected={i === active}
                  className={i === active ? "opt active" : "opt"}
                  onMouseDown={(e) => {
                    e.preventDefault();
                    pick(p);
                  }}
                >
                  {p.label}
                </li>
              ))}
            </ul>
          )}
        </div>
        <button type="button" className="ghost" onClick={locate} disabled={locating}>
          {locating ? "Finding you…" : "Use my location"}
        </button>
      </div>
      {error ? (
        <p className="error" role="alert">{error}</p>
      ) : (
        <p className="hint">
          Try{" "}
          {EXAMPLES.map((e, i) => (
            <span key={e}>
              <button type="button" className="link-btn" onClick={() => tryExample(e)}>{e}</button>
              {i < EXAMPLES.length - 1 ? ", " : ""}
            </span>
          ))}
        </p>
      )}
    </div>
  );
}

function Chips<T extends string | number>({
  label,
  options,
  value,
  onChange,
  render,
}: {
  label: string;
  options: readonly T[];
  value: T;
  onChange: (v: T) => void;
  render?: (v: T) => string;
}) {
  return (
    <div className="chips" role="radiogroup" aria-label={label}>
      {options.map((o) => (
        <button key={o} type="button" role="radio" aria-checked={o === value} className="chip" onClick={() => onChange(o)}>
          {render ? render(o) : String(o)}
        </button>
      ))}
    </div>
  );
}

function Impact({ plan, closest }: { plan: Plan; closest: Plan }) {
  const mine = Math.round(plan.needRate * 100);
  const near = Math.round(closest.needRate * 100);
  const same = plan.stops.map((s) => s.school.id).join() === closest.stops.map((s) => s.school.id).join();
  return (
    <div className="impact">
      <div className="impact-main">
        <span className="impact-num">{mine}%</span>
        <span className="impact-text">
          of students at your schools come from <b>low-income families</b>
        </span>
      </div>
      <div className="impact-compare">
        {same ? (
          <span>The closest schools are already the ones with the most need. Nice.</span>
        ) : (
          <>
            <div className="bar-pair">
              <span className="bp-label">Your plan</span>
              <div className="track"><div className="fill need" style={{ width: `${mine}%` }} /></div>
              <b>{mine}%</b>
            </div>
            <div className="bar-pair">
              <span className="bp-label">Closest schools</span>
              <div className="track"><div className="fill gray" style={{ width: `${near}%` }} /></div>
              <b>{near}%</b>
            </div>
            <p className="impact-foot">
              At the closest schools, only {near}% of students are low-income.
            </p>
          </>
        )}
      </div>
    </div>
  );
}

function StopCard({ n, school, amount, label, focused }: { n: number; school: School; amount: string; label: string; focused: boolean }) {
  return (
    <li className={focused ? "stop focused" : "stop"} id={`school-${school.id}`}>
      <span className="stop-n" aria-hidden="true">{n}</span>
      <div className="stop-body">
        <div className="stop-head">
          <div>
            <b className="stop-name">{school.name}</b>
            <span className="stop-meta">
              {LEVEL_NAMES[school.level]} · {school.miles.toFixed(1)} mi
            </span>
          </div>
          <span className="stop-amount" aria-label={`Give ${amount}`}>{amount}</span>
        </div>
        <p className="stop-why">
          <b>{pct(school.lowIncome, school.students)}%</b> of its {fmt.format(school.students)} students are from
          low-income families.
        </p>
        <p className="stop-contact">
          {school.street}, {school.city} {school.zip}
          {school.phone && (
            <>
              {" · "}
              <a href={`tel:${school.phone.replace(/\D/g, "")}`}>{school.phone}</a>
            </>
          )}
          {school.web && (
            <>
              {" · "}
              <a href={school.web} target="_blank" rel="noreferrer">Website</a>
            </>
          )}
        </p>
      </div>
      <span className="sr-only">{label}</span>
    </li>
  );
}

function routeUrl(place: Place, stops: readonly School[]): string {
  const addr = (s: School) => `${s.name}, ${s.street}, ${s.city}, ${s.state} ${s.zip}`;
  const last = stops[stops.length - 1];
  const params = new URLSearchParams({ api: "1", origin: `${place.lat},${place.lon}`, destination: addr(last), travelmode: "driving" });
  if (stops.length > 1) params.set("waypoints", stops.slice(0, -1).map(addr).join("|"));
  return `https://www.google.com/maps/dir/?${params.toString()}`;
}

export default function Planner() {
  const [place, setPlace] = useState<Place | null>(null);
  const [all, setAll] = useState<School[]>([]);
  const [loading, setLoading] = useState(false);
  const [giftId, setGiftId] = useState(GIFTS[0].id);
  const gift = GIFTS.find((g) => g.id === giftId) ?? GIFTS[0];
  const [amount, setAmountRaw] = useState(gift.start);
  const [draft, setDraft] = useState(String(gift.start)); // what is typed, may be empty
  const setAmount = (next: number | ((a: number) => number)) => {
    const v = typeof next === "function" ? next(amount) : next;
    setAmountRaw(v);
    setDraft(String(v));
  };
  const [levels, setLevels] = useState<ReadonlySet<Level>>(new Set(gift.levels));
  const [radius, setRadius] = useState<(typeof RADII)[number]>(10);
  const [stopCount, setStopCount] = useState(3);
  const [tab, setTab] = useState<Level>(gift.levels[0]);
  const [focus, setFocus] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const resultsRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!place) return;
    let live = true;
    setLoading(true);
    schoolsNear(place, MAX_RADIUS).then((s) => {
      if (!live) return;
      setAll(s);
      setLoading(false);
      resultsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
    return () => {
      live = false;
    };
  }, [place]);

  const chooseGift = (id: string) => {
    const g = GIFTS.find((x) => x.id === id) ?? GIFTS[0];
    setGiftId(g.id);
    setAmount(g.start);
    setLevels(new Set(g.levels));
    setTab(g.levels[0]);
  };
  const toggleLevel = (l: Level) => {
    const next = new Set(levels);
    if (next.has(l)) {
      if (next.size > 1) next.delete(l);
    } else next.add(l);
    setLevels(next);
  };

  const nearby = useMemo(() => all.filter((s) => s.miles <= radius), [all, radius]);
  const candidates = useMemo(() => nearby.filter((s) => levels.has(s.level)), [nearby, levels]);
  const plan = useMemo(() => makePlan(amount, candidates, stopCount, !!gift.money), [amount, candidates, stopCount, gift.money]);
  const closest = useMemo(() => closestPlan(amount, candidates, stopCount, !!gift.money), [amount, candidates, stopCount, gift.money]);
  const stopSchools = plan.stops.map((s) => s.school);
  const browse = useMemo(() => nearby.filter((s) => s.level === tab).sort((a, b) => needRate(b) - needRate(a)), [nearby, tab]);
  const inPlan = new Set(stopSchools.map((s) => s.id));

  const copyPlan = async () => {
    if (!place) return;
    const lines = plan.stops.map(
      (s, i) => `${i + 1}. ${s.school.name} (${s.school.street}, ${s.school.city}) ${s.school.phone}: ${fmtAmount(s.amount, gift)}`,
    );
    const text = `My EquityEngine donation plan (${fmtAmount(plan.given, gift)} near ${place.label})\n${lines.join("\n")}`;
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };

  const pickFromMap = (id: string) => {
    setFocus(id);
    const s = nearby.find((x) => x.id === id);
    if (s && !inPlan.has(id)) setTab(s.level);
    setTimeout(() => document.getElementById(`school-${id}`)?.scrollIntoView({ behavior: "smooth", block: "center" }), 50);
  };

  return (
    <section className="planner" aria-label="Plan your donation">
      <div className="panel form">
        <div className="field">
          <span className="field-n">1</span>
          <div className="field-body">
            <h2>Where are you?</h2>
            <LocationSearch onPick={setPlace} />
          </div>
        </div>

        <div className="field">
          <span className="field-n">2</span>
          <div className="field-body">
            <h2>What are you giving?</h2>
            <Chips label="What you are giving" options={GIFTS.map((g) => g.id)} value={giftId} onChange={chooseGift} render={(id) => GIFTS.find((g) => g.id === id)?.label ?? id} />
            <div className="amount">
              <button type="button" aria-label="Less" onClick={() => setAmount((a) => Math.max(gift.step, a - gift.step))}>−</button>
              <input
                type="number"
                aria-label={`How many ${gift.unit}`}
                min={1}
                max={1000000}
                inputMode="numeric"
                value={draft}
                onChange={(e) => {
                  setDraft(e.target.value);
                  const n = Math.round(e.target.valueAsNumber);
                  if (n >= 1) setAmountRaw(Math.min(1000000, n));
                }}
                onBlur={() => setDraft(String(amount))}
              />
              <button type="button" aria-label="More" onClick={() => setAmount((a) => Math.min(1000000, a + gift.step))}>+</button>
              <span className="amount-unit">{gift.money ? "dollars" : amount === 1 ? gift.unit.replace(/s$/, "") : gift.unit}</span>
            </div>
          </div>
        </div>

        <div className="field">
          <span className="field-n">3</span>
          <div className="field-body">
            <h2>Which schools?</h2>
            <div className="chips" role="group" aria-label="School levels">
              {(["E", "M", "H"] as const).map((l) => (
                <button key={l} type="button" className="chip" aria-pressed={levels.has(l)} onClick={() => toggleLevel(l)}>
                  {LEVEL_NAMES[l]}
                </button>
              ))}
            </div>
            <div className="row-2">
              <div>
                <p className="mini-label">How far will you go?</p>
                <Chips label="Distance" options={RADII} value={radius} onChange={setRadius} render={(r) => `${r} mi`} />
              </div>
              <div>
                <p className="mini-label">How many drop-offs?</p>
                <Chips label="Drop-offs" options={[1, 2, 3, 4, 5] as const} value={stopCount as 1} onChange={setStopCount} />
              </div>
            </div>
          </div>
        </div>
      </div>

      <div ref={resultsRef} className="results" aria-live="polite">
        {!place ? (
          <div className="panel empty">
            <b>Start with your city.</b>
            <span>We&rsquo;ll find the public schools near you and the ones with the most kids in need.</span>
          </div>
        ) : loading ? (
          <div className="panel empty"><span>Finding schools near {place.label}…</span></div>
        ) : candidates.length === 0 ? (
          <div className="panel empty">
            <b>No {[...levels].map((l) => LEVEL_NAMES[l].toLowerCase()).join(" or ")} schools within {radius} miles.</b>
            <span>Try a bigger distance or another school level.</span>
            {radius < MAX_RADIUS && (
              <button type="button" className="ghost" onClick={() => setRadius(MAX_RADIUS)}>Search {MAX_RADIUS} miles</button>
            )}
          </div>
        ) : (
          <>
            <div className="panel plan-panel">
              <div className="plan-top">
                <div>
                  <p className="step-tag">Your donation plan</p>
                  <h2>
                    {fmtAmount(plan.given, gift)} to {plan.stops.length} {plan.stops.length === 1 ? "school" : "schools"} near {place.label}
                  </h2>
                  <p className="sub">
                    Picked from {fmt.format(candidates.length)} {[...levels].map((l) => LEVEL_NAMES[l].toLowerCase()).join(", ")} schools within {radius} miles.
                    {plan.leftover > 0 && ` ${fmtAmount(plan.leftover, gift)} are left over: add a drop-off to place them.`}
                  </p>
                </div>
              </div>

              <Impact plan={plan} closest={closest} />

              <div className="plan-grid">
                <SchoolMap place={place} schools={nearby} stops={stopSchools} onPick={pickFromMap} />
                <ol className="stops">
                  {plan.stops.map((s, i) => (
                    <StopCard key={s.school.id} n={i + 1} school={s.school} amount={fmtAmount(s.amount, gift)} label={`Stop ${i + 1}`} focused={focus === s.school.id} />
                  ))}
                </ol>
              </div>

              <div className="actions">
                <a className="primary" href={routeUrl(place, stopSchools)} target="_blank" rel="noreferrer">Open route in Google Maps</a>
                <button type="button" className="ghost" onClick={copyPlan}>{copied ? "Copied ✓" : "Copy plan"}</button>
                <button type="button" className="ghost" onClick={() => window.print()}>Print</button>
              </div>
            </div>

            <div className="panel">
              <p className="step-tag">Schools near you</p>
              <h2>Every public school within {radius} miles</h2>
              <p className="sub">Sorted by need. Darker dots on the map mean more students from low-income families.</p>
              <div className="tabs" role="tablist" aria-label="School level">
                {(["E", "M", "H"] as const).map((l) => (
                  <button key={l} type="button" role="tab" aria-selected={tab === l} className="tab" onClick={() => setTab(l)}>
                    {LEVEL_NAMES[l]} <span className="count">{nearby.filter((s) => s.level === l).length}</span>
                  </button>
                ))}
              </div>
              <ul className="browse" role="tabpanel">
                {browse.length === 0 && <li className="browse-empty">No {LEVEL_NAMES[tab].toLowerCase()} schools within {radius} miles.</li>}
                {browse.map((s) => {
                  const rate = pct(s.lowIncome, s.students);
                  return (
                    <li key={s.id} id={inPlan.has(s.id) ? undefined : `school-${s.id}`} className={focus === s.id ? "b-row focused" : "b-row"}>
                      <div className="b-name">
                        <b>{s.name}</b>
                        <span>{s.city} · {s.miles.toFixed(1)} mi · {fmt.format(s.students)} students</span>
                      </div>
                      <div className="b-need">
                        <div className="track"><div className="fill need" style={{ width: `${rate}%` }} /></div>
                        <b>{rate}%</b>
                      </div>
                      {inPlan.has(s.id) ? <span className="badge">In your plan</span> : <span className="badge-empty" />}
                    </li>
                  );
                })}
              </ul>
            </div>
          </>
        )}
      </div>
    </section>
  );
}
