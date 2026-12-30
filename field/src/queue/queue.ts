import type { SealedEncounter } from "../sealing/seal.ts";
import { run } from "./database.ts";

/**
 * A record waiting to be sent. The owner is a number, and stays outside the envelope
 * because two people may share a phone and each one sends only their own records.
 */
export interface Waiting extends SealedEncounter {
  owner: number;
}

export async function add(record: Waiting): Promise<void> {
  await run("queue", "readwrite", (store) => store.add(record));
}

export function all(): Promise<Waiting[]> {
  return run<Waiting[]>("queue", "readonly", (store) => store.getAll());
}

export async function remove(ids: readonly string[]): Promise<void> {
  for (const id of ids) await run("queue", "readwrite", (store) => store.delete(id));
}
