import assert from "node:assert/strict";
import { test } from "node:test";
import { GIFTS, closestPlan, fmtAmount, makePlan } from "../src/lib/plan.ts";
import type { School } from "../src/lib/schools.ts";

function school(id: string, students: number, lowIncome: number, miles: number): School {
  return { id, name: id, level: "E", street: "", city: "", state: "", zip: "", phone: "", web: "", lat: 0, lon: 0, students, lowIncome, district: "", miles };
}

const near = school("near-rich", 500, 50, 1); // 10% low-income, closest
const mid = school("mid", 400, 200, 3); // 50%
const far = school("far-poor", 300, 270, 6); // 90%
const all = [near, mid, far];

test("picks the schools with the highest share of low-income students", () => {
  const plan = makePlan(10, all, 2, false);
  assert.deepEqual(plan.stops.map((s) => s.school.id), ["far-poor", "mid"]);
});

test("closest plan picks by distance", () => {
  const plan = closestPlan(10, all, 2, false);
  assert.deepEqual(plan.stops.map((s) => s.school.id), ["near-rich", "mid"]);
});

test("splits in proportion to low-income students and gives everything away", () => {
  const plan = makePlan(47, all, 2, false); // 270:200 of 47 -> 27 and 20
  assert.deepEqual(plan.stops.map((s) => s.amount), [27, 20]);
  assert.equal(plan.given, 47);
  assert.equal(plan.leftover, 0);
});

test("never gives more items than a school has low-income students", () => {
  const tiny = school("tiny", 4, 4, 1);
  const plan = makePlan(300, [tiny, mid], 2, false); // tiny's share (~6) is over its 4 students
  const byId = Object.fromEntries(plan.stops.map((s) => [s.school.id, s.amount]));
  assert.equal(byId.tiny, 4);
  assert.equal(byId.mid, 200);
  assert.equal(plan.leftover, 96);
});

test("reports leftovers when every chosen school is full", () => {
  const plan = makePlan(1000, [far], 1, false);
  assert.equal(plan.given, 270);
  assert.equal(plan.leftover, 730);
});

test("money has no cap", () => {
  const plan = makePlan(1000, [far], 1, true);
  assert.equal(plan.given, 1000);
});

test("plan is better targeted than the closest schools", () => {
  assert.ok(makePlan(10, all, 1, false).needRate > closestPlan(10, all, 1, false).needRate);
});

test("empty inputs give an empty plan", () => {
  const plan = makePlan(10, [], 3, false);
  assert.equal(plan.stops.length, 0);
  assert.equal(plan.given, 0);
});

test("formats amounts in plain words", () => {
  const laptops = GIFTS.find((g) => g.id === "laptops")!;
  const money = GIFTS.find((g) => g.id === "money")!;
  assert.equal(fmtAmount(1, laptops), "1 laptop");
  assert.equal(fmtAmount(1200, laptops), "1,200 laptops");
  assert.equal(fmtAmount(1500, money), "$1,500");
});
