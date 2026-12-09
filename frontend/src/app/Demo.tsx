"use client";

import { useEffect, useRef, useState } from "react";
import { fairShare, firstCome, schoolsHelped } from "../lib/fair";
import type { DemoData } from "../lib/types";

const fmt = new Intl.NumberFormat("en-US");
type Mode = "fcfs" | "fair";

/** "Erick Indep School District 51" -> "Erick" */
function shortName(name: string): string {
  const cut = name.split(/\s+(Indep|Independent|Public|School|Schools|Sch|Dist|District|ISD|Pub)\b/i)[0];
  return cut.trim() || name;
}

/** Slider position 0..1000 <-> boxes, on a log scale so small amounts are easy to pick. */
function toBoxes(pos: number, max: number): number {
  return Math.round(Math.exp((pos / 1000) * Math.log(max + 1)) - 1);
}
function toPos(boxes: number, max: number): number {
  return Math.round((1000 * Math.log(boxes + 1)) / Math.log(max + 1));
}

function message(mode: Mode, helped: number, other: number, total: number): string {
  if (helped === other) return `Both rules help ${helped} of ${total} schools when there are this many boxes.`;
  if (mode === "fair") return `Same boxes, ${helped - other} more schools helped than first come, first served (${other}).`;
  return `${total - helped} schools got nothing. Switch to Fair share to help ${other}.`;
}

export default function Demo({ data }: { data: DemoData }) {
  const real = data.lot.real_units;
  const max = data.total_demand;
  const needs = data.districts.map((d) => d.demand);
  const total = needs.length;

  const [mode, setMode] = useState<Mode>("fair");
  const [boxes, setBoxes] = useState(real);
  const [given, setGiven] = useState(0); // boxes handed out so far (animated)
  const [playing, setPlaying] = useState(false);
  const frame = useRef(0);

  useEffect(() => () => cancelAnimationFrame(frame.current), []);

  const play = (target = boxes) => {
    cancelAnimationFrame(frame.current);
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setGiven(target);
      return;
    }
    setPlaying(true);
    const start = performance.now();
    const ms = 2600;
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / ms);
      const eased = 1 - Math.pow(1 - t, 2);
      setGiven(Math.round(target * eased));
      if (t < 1) frame.current = requestAnimationFrame(tick);
      else setPlaying(false);
    };
    frame.current = requestAnimationFrame(tick);
  };

  const pickMode = (m: Mode) => {
    setMode(m);
    if (given > 0) play();
  };

  const allot = mode === "fair" ? fairShare(given, needs) : firstCome(given, needs);
  const helped = schoolsHelped(allot);
  const done = given === boxes && given > 0 && !playing;
  const otherHelped = schoolsHelped(mode === "fair" ? firstCome(boxes, needs) : fairShare(boxes, needs));

  return (
    <section id="demo" className="panel" aria-labelledby="demo-title">
      <p className="step-tag">1 · See it happen</p>
      <h2 id="demo-title">
        {fmt.format(boxes)} Wi-Fi boxes. {total} schools want them.
      </h2>
      <p className="sub">
        Real used Wi-Fi boxes from a U.S. government sale, and real Oklahoma school districts that
        asked for them. Pick a rule, then hand them out.
      </p>

      <div className="controls">
        <div className="segmented" role="radiogroup" aria-label="How to hand them out">
          <button type="button" role="radio" aria-checked={mode === "fcfs"} className={mode === "fcfs" ? "seg on-gray" : "seg"} onClick={() => pickMode("fcfs")}>
            First come, first served
          </button>
          <button type="button" role="radio" aria-checked={mode === "fair"} className={mode === "fair" ? "seg on-green" : "seg"} onClick={() => pickMode("fair")}>
            Fair share
          </button>
        </div>
        <button type="button" className="primary big-btn" onClick={() => play()} disabled={playing}>
          {playing ? "Handing out…" : given > 0 ? "Hand them out again" : `Hand out ${fmt.format(boxes)} boxes`}
        </button>
      </div>

      <div className="scoreboard" aria-live="polite">
        <div>
          <span className={mode === "fair" ? "score green" : "score"}>{helped}</span>
          <span className="score-of">of {total} schools helped</span>
        </div>
        <div className="given">
          <span className="given-num">{fmt.format(given)}</span> boxes given
        </div>
      </div>

      <div className="schools">
        {data.districts.map((d, i) => {
          const got = allot[i];
          const pct = got > 0 ? Math.max(14, Math.min(100, (100 * got) / d.demand)) : 0;
          const state = given === 0 ? "" : got > 0 ? `got ${mode}` : done ? "empty" : "";
          return (
            <div key={d.id} className={`school ${state}`} title={`${d.name}, ${d.city}: ${got} of ${d.demand} asked`}>
              <span className="school-fill" style={{ height: `${pct}%` }} />
              <span className="school-name">{shortName(d.name)}</span>
              <span className="school-got">{given === 0 ? "–" : got}</span>
            </div>
          );
        })}
      </div>

      <p className={done ? "callout show" : "callout"} aria-live="polite">
        {done && message(mode, helped, otherHelped, total)}
      </p>

      <div className="slider-row">
        <label htmlFor="boxes">What if there were more boxes?</label>
        <input
          id="boxes"
          type="range"
          min={0}
          max={1000}
          value={toPos(boxes, max)}
          onChange={(e) => {
            const b = Math.max(1, toBoxes(e.target.valueAsNumber, max));
            cancelAnimationFrame(frame.current);
            setPlaying(false);
            setBoxes(b);
            setGiven(b);
          }}
        />
        <span className="slider-val">{fmt.format(boxes)}</span>
        {boxes !== real && (
          <button type="button" className="link-btn" onClick={() => { setBoxes(real); play(real); }}>
            Back to real ({real})
          </button>
        )}
      </div>
    </section>
  );
}
