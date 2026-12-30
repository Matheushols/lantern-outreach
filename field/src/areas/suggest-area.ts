import type { Area } from "../field-data.ts";
import { findArea } from "./find-area.ts";

/**
 * Turns the position of the phone into the name of an area.
 * The coordinates exist only inside this function: they are never stored, returned or sent (R06).
 */
export function suggestArea(areas: readonly Area[]): Promise<number | null> {
  if (!areas.some((area) => area.boundary)) return Promise.resolve(null);
  return new Promise((resolve) => {
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => resolve(findArea([coords.longitude, coords.latitude], areas)),
      () => resolve(null), // refused or not available: the worker chooses the area
      { maximumAge: 60_000, timeout: 20_000 },
    );
  });
}
