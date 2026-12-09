"use client";

import { useId, useState } from "react";
import { fairShare, firstCome, schoolsHelped } from "../lib/fair";

interface School {
  readonly id: number;
  readonly name: string;
  readonly need: number;
}

interface Preset {
  readonly label: string;
  readonly item: string;
  readonly count: number;
  readonly schools: readonly [string, number][];
}

const PRESETS: readonly Preset[] = [
  { label: "Old laptops", item: "laptops", count: 50, schools: [["Maple Elementary", 40], ["Riverside Middle", 25], ["Hilltop High", 60], ["Cedar Rural School", 10]] },
  { label: "Library books", item: "books", count: 300, schools: [["Oak Street Library", 250], ["Pine Elementary", 120], ["Lakeview Middle", 90], ["Sunset Charter", 40], ["Valley Rural School", 20]] },
  { label: "Winter coats", item: "coats", count: 80, schools: [["North Elementary", 70], ["South Elementary", 45], ["East Middle", 30]] },
];

function load(p: Preset): School[] {
  return p.schools.map(([name, need], i) => ({ id: i + 1, name, need }));
}

function clamp(n: number, max: number): number {
  return Number.isFinite(n) ? Math.max(0, Math.min(max, Math.round(n))) : 0;
}

export default function Planner() {
  const uid = useId();
  const [preset, setPreset] = useState(0);
  const [item, setItem] = useState(PRESETS[0].item);
  const [count, setCount] = useState(PRESETS[0].count);
  const [schools, setSchools] = useState<readonly School[]>(load(PRESETS[0]));
  const [nextId, setNextId] = useState(100);
  const [copied, setCopied] = useState(false);

  const needs = schools.map((s) => s.need);
  const fair = fairShare(count, needs);
  const fcfs = firstCome(count, needs);
  const word = item.trim() || "items";
  const asked = needs.reduce((a, b) => a + b, 0);

  const choose = (i: number) => {
    setPreset(i);
    setItem(PRESETS[i].item);
    setCount(PRESETS[i].count);
    setSchools(load(PRESETS[i]));
  };
  const update = (id: number, patch: Partial<School>) => {
    setPreset(-1);
    setSchools((list) => list.map((s) => (s.id === id ? { ...s, ...patch } : s)));
  };
  const remove = (id: number) => setSchools((list) => list.filter((s) => s.id !== id));
  const add = () => {
    setSchools((list) => [...list, { id: nextId, name: `School ${list.length + 1}`, need: 20 }]);
    setNextId((n) => n + 1);
  };

  const copyPlan = async () => {
    const lines = schools.map((s, i) => `• ${s.name}: ${fair[i]} of ${s.need} ${word}`);
    const text = `Fair share plan: ${count} ${word}\n${lines.join("\n")}\n\nMade with EquityEngine`;
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };

  return (
    <section id="planner" className="panel" aria-labelledby="planner-title">
      <p className="step-tag">2 · Try it yourself</p>
      <h2 id="planner-title">Make your own fair share plan</h2>
      <p className="sub">Giving something away? Tell us what you have and who needs it.</p>

      <div className="chips" role="group" aria-label="Start from an example">
        {PRESETS.map((p, i) => (
          <button key={p.label} type="button" className="chip" aria-pressed={preset === i} onClick={() => choose(i)}>
            {p.label}
          </button>
        ))}
      </div>

      <div className="give-row">
        <label htmlFor={`${uid}-count`}>I have</label>
        <div className="stepper">
          <button type="button" aria-label="Fewer" onClick={() => setCount((c) => Math.max(0, c - 10))}>−</button>
          <input
            id={`${uid}-count`}
            type="number"
            min={0}
            max={100000}
            inputMode="numeric"
            value={count}
            onChange={(e) => setCount(clamp(e.target.valueAsNumber, 100000))}
            className="num"
          />
          <button type="button" aria-label="More" onClick={() => setCount((c) => Math.min(100000, c + 10))}>+</button>
        </div>
        <label htmlFor={`${uid}-item`} className="sr-only">What you are giving</label>
        <input id={`${uid}-item`} value={item} onChange={(e) => setItem(e.target.value)} className="text" maxLength={30} />
        <span className="muted">for schools that asked for {asked}.</span>
      </div>

      <div className="plan">
        {schools.map((s, i) => {
          const pct = s.need ? Math.min(100, (100 * fair[i]) / s.need) : 0;
          return (
            <div className="plan-row" key={s.id}>
              <input aria-label="School name" value={s.name} onChange={(e) => update(s.id, { name: e.target.value })} className="text name" maxLength={40} />
              <label className="need">
                <span>needs</span>
                <input
                  aria-label={`How many ${s.name} needs`}
                  type="number"
                  min={0}
                  max={100000}
                  inputMode="numeric"
                  value={s.need}
                  onChange={(e) => update(s.id, { need: clamp(e.target.valueAsNumber, 100000) })}
                  className="num small"
                />
              </label>
              <div className="gives">
                <div className="track">
                  <div className="fill" style={{ width: `${pct}%` }} />
                </div>
                <b>{fair[i]}</b>
              </div>
              <button type="button" className="icon-btn" onClick={() => remove(s.id)} aria-label={`Remove ${s.name}`} title="Remove" disabled={schools.length <= 1}>
                ×
              </button>
            </div>
          );
        })}
        <button type="button" className="add-btn" onClick={add} disabled={schools.length >= 20}>
          + Add a school
        </button>
      </div>

      <div className="verdict">
        <div className="v-col">
          <span className="v-big green">{schoolsHelped(fair)}/{schools.length}</span>
          <span className="v-label">schools helped, fair share</span>
        </div>
        <div className="v-col">
          <span className="v-big">{schoolsHelped(fcfs)}/{schools.length}</span>
          <span className="v-label">first come, first served</span>
        </div>
        <button type="button" className="primary" onClick={copyPlan}>
          {copied ? "Copied ✓" : "Copy plan"}
        </button>
      </div>
    </section>
  );
}
