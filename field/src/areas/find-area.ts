import type { Area } from "../field-data.ts";

type Point = readonly [longitude: number, latitude: number];

/** Finds the area that contains a point. Runs on the phone, with the map it already has. */
export function findArea(point: Point, areas: readonly Area[]): number | null {
  for (const area of areas) {
    const [outside, ...holes] = area.boundary?.coordinates ?? [];
    if (outside && inRing(point, outside) && !holes.some((hole) => inRing(point, hole))) {
      return area.id;
    }
  }
  return null;
}

/** Counts how many sides a line going east from the point crosses. Odd means inside. */
function inRing([x, y]: Point, ring: readonly Point[]): boolean {
  let inside = false;
  for (const [index, [x1, y1]] of ring.entries()) {
    const [x2, y2] = ring[(index + 1) % ring.length] ?? [x1, y1];
    if (y1 > y !== y2 > y && x < ((x2 - x1) * (y - y1)) / (y2 - y1) + x1) inside = !inside;
  }
  return inside;
}
