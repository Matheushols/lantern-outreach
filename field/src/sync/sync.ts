import type { SealedEncounter } from "../sealing/seal.ts";

export type Answer = "saved" | "rejected";

/** What the sync needs from the phone. The tests replace it. */
export interface Phone {
  waiting(): Promise<SealedEncounter[]>;
  remove(ids: string[]): Promise<void>;
  /** Sends a batch. Fails, or answers for each identifier it knows about. */
  send(records: SealedEncounter[]): Promise<Map<string, Answer>>;
}

const BATCH = 50;

/**
 * Sends everything that is waiting. A record is removed only after the server answered for it:
 * without an answer it stays, and sending it twice does no harm (R03).
 */
export async function sendWaiting(phone: Phone): Promise<{ sent: number; rejected: number }> {
  const total = { sent: 0, rejected: 0 };
  const records = await phone.waiting();
  for (let start = 0; start < records.length; start += BATCH) {
    const batch = records.slice(start, start + BATCH);
    const answers = await phone.send(batch);
    const answered = batch.map(({ id }) => id).filter((id) => answers.has(id));
    await phone.remove(answered);
    const rejected = answered.filter((id) => answers.get(id) === "rejected").length;
    total.rejected += rejected;
    total.sent += answered.length - rejected;
  }
  return total;
}

export async function postRecords(records: SealedEncounter[]): Promise<Map<string, Answer>> {
  const token = /(?:^|; )csrftoken=([^;]+)/.exec(document.cookie)?.[1] ?? "";
  const response = await fetch("/api/sync", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRFToken": token },
    body: JSON.stringify({
      // The server compares it with its own clock (section 8.5).
      sentAt: new Date().toISOString(),
      records: records.map(({ id, iv, content, wrappedKey }) => ({ id, iv, content, wrappedKey })),
    }),
    redirect: "manual",
    signal: AbortSignal.timeout(30_000),
  });
  if (!response.ok) throw new Error(`The server answered ${response.status}`);
  const { results } = (await response.json()) as { results: { id: string; status: string }[] };
  const known = results.filter(({ status }) => status === "saved" || status === "rejected");
  return new Map(known.map(({ id, status }) => [id, status as Answer]));
}
