/**
 * The EquityEngine planner.
 *
 * 1. Keep schools of the chosen levels within your distance.
 * 2. Pick your drop-off stops: the schools with the highest share of low-income students
 *    (ties: more low-income students, then closer).
 * 3. Split what you give in proportion to each stop's low-income students, never more than one
 *    item per low-income student, in whole items (largest remainder rounding).
 *
 * The same split is run on "the closest schools" so you can see the difference.
 */

import type { Level, School } from "./schools";

export interface Gift {
  readonly id: string;
  readonly label: string;
  readonly unit: string;
  readonly levels: readonly Level[];
  readonly start: number;
  readonly step: number;
  readonly money?: boolean;
}

export const GIFTS: readonly Gift[] = [
  { id: "laptops", label: "Laptops", unit: "laptops", levels: ["M", "H"], start: 30, step: 5 },
  { id: "books", label: "Books", unit: "books", levels: ["E"], start: 200, step: 25 },
  { id: "supplies", label: "School supply kits", unit: "kits", levels: ["E", "M"], start: 100, step: 10 },
  { id: "coats", label: "Winter coats", unit: "coats", levels: ["E", "M", "H"], start: 60, step: 10 },
  { id: "money", label: "Money", unit: "dollars", levels: ["E", "M", "H"], start: 1000, step: 100, money: true },
];

export interface Stop {
  readonly school: School;
  readonly amount: number;
}

export interface Plan {
  readonly stops: readonly Stop[];
  readonly given: number;
  readonly leftover: number;
  /** Low-income students at the schools you give to. */
  readonly kidsInNeed: number;
  /** Share of students who are low-income at those schools, weighted by what each gets. */
  readonly needRate: number;
}

export function needRate(s: School): number {
  return s.students > 0 ? s.lowIncome / s.students : 0;
}

function split(total: number, schools: readonly School[], money: boolean): number[] {
  const caps = schools.map((s) => (money ? Infinity : s.lowIncome));
  const amounts = schools.map(() => 0);
  let left = total;
  let active = schools.map((_, i) => i).filter((i) => caps[i] > 0);
  // Proportional share; schools that hit their cap drop out and the rest is shared again.
  while (left > 0 && active.length > 0) {
    const weight = active.reduce((sum, i) => sum + schools[i].lowIncome, 0);
    if (weight === 0) break;
    const capped = active.filter((i) => (left * schools[i].lowIncome) / weight >= caps[i] - amounts[i]);
    if (capped.length === 0) {
      const exact = active.map((i) => (left * schools[i].lowIncome) / weight);
      const floors = exact.map(Math.floor);
      let rest = left - floors.reduce((a, b) => a + b, 0);
      active.forEach((i, k) => (amounts[i] += floors[k]));
      const order = active.map((i, k) => [i, exact[k] - floors[k]] as const).sort((a, b) => b[1] - a[1]);
      for (const [i] of order) {
        if (rest <= 0) break;
        amounts[i] += 1;
        rest -= 1;
      }
      left = 0;
      break;
    }
    for (const i of capped) {
      left -= caps[i] - amounts[i];
      amounts[i] = caps[i];
    }
    active = active.filter((i) => !capped.includes(i));
  }
  return amounts;
}

function summarize(chosen: readonly School[], amounts: number[], total: number): Plan {
  const stops = chosen.map((school, i) => ({ school, amount: amounts[i] })).filter((s) => s.amount > 0);
  const given = stops.reduce((a, s) => a + s.amount, 0);
  const rate = given > 0 ? stops.reduce((a, s) => a + needRate(s.school) * s.amount, 0) / given : 0;
  return {
    stops,
    given,
    leftover: total - given,
    kidsInNeed: stops.reduce((a, s) => a + s.school.lowIncome, 0),
    needRate: rate,
  };
}

export function makePlan(total: number, schools: readonly School[], stops: number, money: boolean): Plan {
  const ranked = [...schools].sort(
    (a, b) => needRate(b) - needRate(a) || b.lowIncome - a.lowIncome || a.miles - b.miles,
  );
  const chosen = ranked.slice(0, stops);
  return summarize(chosen, split(total, chosen, money), total);
}

export function closestPlan(total: number, schools: readonly School[], stops: number, money: boolean): Plan {
  const chosen = [...schools].sort((a, b) => a.miles - b.miles).slice(0, stops);
  return summarize(chosen, split(total, chosen, money), total);
}

export function fmtAmount(n: number, gift: Gift): string {
  const num = new Intl.NumberFormat("en-US").format(n);
  if (gift.money) return `$${num}`;
  return `${num} ${n === 1 ? gift.unit.replace(/s$/, "") : gift.unit}`;
}
