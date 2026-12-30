import { run } from "./queue/database.ts";

/** What the phone needs to know before going out. It has nothing about clients. */
export interface FieldData {
  user: { id: number; name: string };
  shifts: { id: number; name: string; startsAt: string }[];
  areas: Area[];
  services: Choice[];
  partners: Choice[];
  /** Public key of the server, in Base64. */
  sealingKey: string;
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
  | { state: "blocked" }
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
  if (response.status === 403) {
    await run("settings", "readwrite", (store) => store.delete("field-data"));
    return { state: "blocked" };
  }
  if (!response.ok) return { state: "offline" };
  const data = (await response.json()) as FieldData;
  await run("settings", "readwrite", (store) => store.put(data, "field-data"));
  return { state: "ready", data };
}

/** The lists of the last time there was a connection. */
export function savedFieldData(): Promise<FieldData | undefined> {
  return run<FieldData | undefined>("settings", "readonly", (store) => store.get("field-data"));
}
