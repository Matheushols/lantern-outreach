import assert from "node:assert/strict";
import { test } from "node:test";
import type { Area } from "../field-data.ts";
import { findArea } from "./find-area.ts";

const square = (west: number, south: number, size: number): [number, number][] => [
  [west, south],
  [west + size, south],
  [west + size, south + size],
  [west, south + size],
  [west, south],
];
const area = (id: number, ...coordinates: [number, number][][]): Area => ({
  id,
  name: `Area ${id}`,
  boundary: { coordinates },
});

test("finds the area that contains the point", () => {
  const areas = [area(1, square(0, 0, 10)), area(2, square(10, 0, 10))];
  assert.equal(findArea([5, 5], areas), 1);
  assert.equal(findArea([15, 5], areas), 2);
  assert.equal(findArea([25, 5], areas), null);
});

test("a point on a shared border belongs to exactly one area", () => {
  const areas = [area(1, square(0, 0, 10)), area(2, square(10, 0, 10))];
  assert.equal(findArea([10, 5], areas), 2);
});

test("a hole is outside", () => {
  const areas = [area(1, square(0, 0, 10), square(4, 4, 2)), area(2, square(4, 4, 2))];
  assert.equal(findArea([5, 5], areas), 2);
});

test("works with concave shapes and with areas without a map", () => {
  const letterL = [[0, 0], [10, 0], [10, 2], [2, 2], [2, 10], [0, 10], [0, 0]] as [number, number][];
  const areas = [{ id: 9, name: "Unmapped", boundary: null }, area(1, letterL)];
  assert.equal(findArea([1, 9], areas), 1);
  assert.equal(findArea([9, 9], areas), null);
});
