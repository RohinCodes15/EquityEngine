/**
 * The two ways to hand out a pile of items, in plain code.
 *
 * firstCome: fill each school completely, in order, until the items run out.
 * fairShare: hand out one item at a time to the school with the smallest share of what it
 * asked for. That keeps raising the worst-off school first, the same goal the full
 * OR-Tools engine optimizes on the server.
 */

export function firstCome(items: number, needs: readonly number[]): number[] {
  let left = items;
  return needs.map((need) => {
    const give = Math.min(need, left);
    left -= give;
    return give;
  });
}

export function fairShare(items: number, needs: readonly number[]): number[] {
  const got = needs.map(() => 0);
  let left = Math.min(items, needs.reduce((a, b) => a + b, 0));
  while (left > 0) {
    let pick = -1;
    for (let i = 0; i < needs.length; i++) {
      if (got[i] >= needs[i]) continue;
      if (pick === -1 || got[i] * needs[pick] < got[pick] * needs[i]) pick = i;
    }
    if (pick === -1) break;
    got[pick] += 1;
    left -= 1;
  }
  return got;
}

export function schoolsHelped(got: readonly number[]): number {
  return got.filter((n) => n > 0).length;
}
