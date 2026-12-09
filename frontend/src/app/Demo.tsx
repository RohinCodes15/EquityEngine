"use client";

import { useState } from "react";
import type { DemoData, District, MethodResult } from "../lib/types";

const fmt = new Intl.NumberFormat("en-US");

function share(units: number, demand: number): number {
  return demand === 0 ? 0 : Math.min(100, (100 * units) / demand);
}

function MethodCard({
  title,
  how,
  result,
  total,
  highlight,
}: {
  title: string;
  how: string;
  result: MethodResult;
  total: number;
  highlight?: boolean;
}) {
  const s = result.summary;
  return (
    <div className={highlight ? "card engine" : "card"}>
      <h3>{title}</h3>
      <p className="how">{how}</p>
      <div className="big">
        {s.districts_served} <small>of {total}</small>
      </div>
      <p className="stat-label">districts get equipment</p>
      <div className="minor">
        <span>
          <b>{fmt.format(s.units)}</b> units shipped
        </span>
        <span>
          <b>{s.districts_served === total ? `${s.min_share_pct}%` : "0%"}</b> smallest share
        </span>
      </div>
    </div>
  );
}

function DistrictRow({ d, fcfs, engine }: { d: District; fcfs: number; engine: number }) {
  return (
    <div className="row">
      <div>
        <div className="name" title={d.name}>
          {d.name}
        </div>
        <div className="meta">
          {d.city}, {d.state} · asked for {fmt.format(d.demand)}
        </div>
      </div>
      <div className="bars">
        <div className="bar" aria-label={`First come, first served: ${fcfs} units`}>
          <div className="track">
            <div className="fill fcfs" style={{ width: `${share(fcfs, d.demand)}%` }} />
          </div>
          <span>{fmt.format(fcfs)}</span>
        </div>
        <div className="bar" aria-label={`EquityEngine: ${engine} units`}>
          <div className="track">
            <div className="fill engine" style={{ width: `${share(engine, d.demand)}%` }} />
          </div>
          <span>{fmt.format(engine)}</span>
        </div>
      </div>
    </div>
  );
}

export default function Demo({ data }: { data: DemoData }) {
  const [index, setIndex] = useState(0);
  const scenario = data.scenarios[index];
  const total = data.districts.length;
  const label = (supply: number, i: number) =>
    i === 0
      ? `Real lot: ${fmt.format(supply)}`
      : `${Math.round((100 * supply) / data.total_demand)}% of demand`;

  return (
    <section aria-labelledby="demo">
      <h2 id="demo">Live example</h2>
      <div className="lot">
        <b>{fmt.format(data.lot.real_units)}</b> {data.lot.description} ({data.lot.location},{" "}
        {data.lot.source}) can go to <b>{total}</b> Oklahoma school districts that together asked
        for <b>{fmt.format(data.total_demand)}</b> access points.
      </div>

      <p className="stat-label" id="supply-label">
        How much supply is available?
      </p>
      <div className="chips" role="group" aria-labelledby="supply-label">
        {data.scenarios.map((s, i) => (
          <button
            key={s.supply}
            type="button"
            className="chip"
            aria-pressed={i === index}
            onClick={() => setIndex(i)}
          >
            {label(s.supply, i)}
          </button>
        ))}
      </div>

      <div className="compare">
        <MethodCard
          title="First come, first served"
          how="Fill each request in the order it was filed until supply runs out."
          result={scenario.fcfs}
          total={total}
        />
        <MethodCard
          title="EquityEngine"
          how="Raise the smallest share any district gets, then ship as many units as possible."
          result={scenario.engine}
          total={total}
          highlight
        />
      </div>

      <div className="legend" aria-hidden="true">
        <span>
          <i style={{ background: "var(--fcfs)" }} />
          First come, first served
        </span>
        <span>
          <i style={{ background: "var(--engine)" }} />
          EquityEngine
        </span>
        <span>Bar = share of what the district asked for. Sorted by request date.</span>
      </div>
      <div className="rows">
        {data.districts.map((d) => (
          <DistrictRow
            key={d.id}
            d={d}
            fcfs={scenario.fcfs.by_district[d.id] ?? 0}
            engine={scenario.engine.by_district[d.id] ?? 0}
          />
        ))}
      </div>
    </section>
  );
}
