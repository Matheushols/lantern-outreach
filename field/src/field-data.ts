/** What the phone needs to know before going out. It has nothing about clients. */
export interface FieldData {
  user: { id: number; name: string };
  shifts: { id: number; name: string; startsAt: string }[];
  areas: Area[];
  services: Choice[];
  partners: Choice[];
}

export interface Choice {
  id: number;
  name: string;
}

export interface Area extends Choice {
  /** Rings of longitude and latitude, as in GeoJSON. The first is the outside, the others are holes. */
  boundary: { coordinates: [number, number][][] } | null;
}

export type Loaded =
  | { state: "ready"; data: FieldData }
  | { state: "signed-out" }
  | { state: "offline" };

export async function loadFieldData(): Promise<Loaded> {
  let response: Response;
  try {
    // A redirect means that some page wants attention first, such as the change of a password.
    response = await fetch("/api/field", { redirect: "manual", signal: AbortSignal.timeout(15_000) });
  } catch {
    return { state: "offline" };
  }
  if (response.status === 401 || response.type === "opaqueredirect") return { state: "signed-out" };
  if (!response.ok) return { state: "offline" };
  return { state: "ready", data: (await response.json()) as FieldData };
}
