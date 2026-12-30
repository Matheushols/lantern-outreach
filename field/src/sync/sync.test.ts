import assert from "node:assert/strict";
import { test } from "node:test";
import type { SealedEncounter } from "../sealing/seal.ts";
import { type Answer, type Phone, sendWaiting } from "./sync.ts";

const record = (id: number): SealedEncounter => ({
  id: String(id),
  iv: "",
  content: "",
  wrappedKey: "",
});

/** A phone with some records and a server that answers as told. */
function phone(size: number, send: Phone["send"]): Phone & { left: () => string[] } {
  let records = Array.from({ length: size }, (_, index) => record(index));
  return {
    waiting: async () => records,
    remove: async (ids) => {
      records = records.filter(({ id }) => !ids.includes(id));
    },
    send,
    left: () => records.map(({ id }) => id),
  };
}

const all = (answer: Answer) => async (records: SealedEncounter[]) =>
  new Map(records.map(({ id }) => [id, answer]));

test("removes what the server confirmed, in batches", async () => {
  const sizes: number[] = [];
  const device = phone(120, async (records) => {
    sizes.push(records.length);
    return all("saved")(records);
  });
  assert.deepEqual(await sendWaiting(device), { sent: 120, rejected: 0 });
  assert.deepEqual(device.left(), []);
  assert.deepEqual(sizes, [50, 50, 20]);
});

test("keeps everything when the connection fails", async () => {
  const device = phone(3, () => Promise.reject(new Error("no connection")));
  await assert.rejects(sendWaiting(device));
  assert.equal(device.left().length, 3);
});

test("keeps a record that got no answer, and removes a rejected one", async () => {
  const device = phone(3, async () => new Map<string, Answer>([["0", "saved"], ["1", "rejected"]]));
  assert.deepEqual(await sendWaiting(device), { sent: 1, rejected: 1 });
  assert.deepEqual(device.left(), ["2"]);
});

test("a failure in the second batch keeps the first one confirmed", async () => {
  let calls = 0;
  const device = phone(80, (records) =>
    ++calls === 1 ? all("saved")(records) : Promise.reject(new Error("no connection")),
  );
  await assert.rejects(sendWaiting(device));
  assert.equal(device.left().length, 30);
});
