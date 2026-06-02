export interface Range {
  start: number;
  end: number;
}

/**
 * Given a sorted list of skip ranges and a current time, return the end of the
 * range that contains t, or null if t is not inside any range.
 * Uses binary search for O(log n) — important when cuts.length is 1500+.
 */
export function findSkipEnd(sortedRanges: Range[], t: number): number | null {
  let lo = 0;
  let hi = sortedRanges.length - 1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    const r = sortedRanges[mid];
    if (t < r.start) hi = mid - 1;
    else if (t >= r.end) lo = mid + 1;
    else return r.end;
  }
  return null;
}

/**
 * Merge overlapping or touching ranges. Input may be unsorted.
 */
export function mergeRanges(ranges: Range[]): Range[] {
  if (ranges.length === 0) return [];
  const sorted = [...ranges].sort((a, b) => a.start - b.start);
  const out: Range[] = [sorted[0]];
  for (let i = 1; i < sorted.length; i++) {
    const last = out[out.length - 1];
    const cur = sorted[i];
    if (cur.start <= last.end) {
      last.end = Math.max(last.end, cur.end);
    } else {
      out.push({ start: cur.start, end: cur.end });
    }
  }
  return out;
}

/**
 * Compute the "edited" duration (original − sum of cuts).
 */
export function editedDuration(originalSec: number, skipRanges: Range[]): number {
  const total = skipRanges.reduce((s, r) => s + (r.end - r.start), 0);
  return Math.max(0, originalSec - total);
}

/**
 * Convert a position in the "edited" timeline (post-cuts) to a position in the
 * raw source timeline. Used so the timeline UI can show the kept duration
 * but seeking maps back to the right place in the source video.
 */
export function editedToSource(editedSec: number, skipRanges: Range[]): number {
  let acc = 0;
  let lastSourceEnd = 0;
  for (const r of skipRanges) {
    const keptBefore = r.start - lastSourceEnd;
    if (acc + keptBefore > editedSec) {
      return lastSourceEnd + (editedSec - acc);
    }
    acc += keptBefore;
    lastSourceEnd = r.end;
  }
  return lastSourceEnd + (editedSec - acc);
}

/**
 * Inverse of editedToSource.
 */
export function sourceToEdited(sourceSec: number, skipRanges: Range[]): number {
  let removed = 0;
  for (const r of skipRanges) {
    if (sourceSec < r.start) break;
    if (sourceSec < r.end) {
      removed += sourceSec - r.start;
      break;
    }
    removed += r.end - r.start;
  }
  return Math.max(0, sourceSec - removed);
}
