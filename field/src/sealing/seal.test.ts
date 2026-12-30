import assert from "node:assert/strict";
import { constants, createDecipheriv, generateKeyPairSync, privateDecrypt } from "node:crypto";
import { test } from "node:test";
import type { Encounter } from "../encounter.ts";
import { importServerKey, type SealedEncounter, seal } from "./seal.ts";

const { publicKey, privateKey } = generateKeyPairSync("rsa", { modulusLength: 2048 });
const serverKey = await importServerKey(
  publicKey.export({ type: "spki", format: "der" }).toString("base64"),
);

const encounter: Encounter = {
  id: "0b7e2c1a-5f0e-4c3b-9d55-3a1f0c9e7a10",
  shift: 1,
  area: 2,
  recordedBy: 3,
  recordedAt: "2027-01-20T04:10:00.000Z",
  services: [{ type: 1, quantity: 2 }],
  note: "Blue tent, José",
  clientHint: "Captain",
  followUp: true,
  referral: null,
};

function open({ iv, content, wrappedKey }: SealedEncounter, id: string): unknown {
  const padding = constants.RSA_PKCS1_OAEP_PADDING;
  const wrapped = Buffer.from(wrappedKey, "base64");
  const key = privateDecrypt({ key: privateKey, padding, oaepHash: "sha256" }, wrapped);
  const bytes = Buffer.from(content, "base64");
  const decipher = createDecipheriv("aes-256-gcm", key, Buffer.from(iv, "base64"));
  decipher.setAAD(Buffer.from(id)).setAuthTag(bytes.subarray(-16));
  const text = Buffer.concat([decipher.update(bytes.subarray(0, -16)), decipher.final()]);
  return JSON.parse(text.toString("utf8"));
}

test("the private key opens what the phone sealed", async () => {
  assert.deepEqual(open(await seal(encounter, serverKey), encounter.id), encounter);
});

test("nothing readable is left outside the envelope", async () => {
  const sealed = await seal(encounter, serverKey);
  assert.deepEqual(Object.keys(sealed).sort(), ["content", "id", "iv", "wrappedKey"]);
  assert.doesNotMatch(Buffer.from(sealed.content, "base64").toString("latin1"), /tent|Captain/);
});

test("another identifier does not open the envelope", async () => {
  const sealed = await seal(encounter, serverKey);
  assert.throws(() => open(sealed, "11111111-5f0e-4c3b-9d55-3a1f0c9e7a10"));
});

test("sealing twice gives different envelopes", async () => {
  const [first, second] = [await seal(encounter, serverKey), await seal(encounter, serverKey)];
  assert.notEqual(first.content, second.content);
  assert.notEqual(first.wrappedKey, second.wrappedKey);
});

test("the public key cannot open anything", async () => {
  assert.deepEqual(serverKey.usages, ["encrypt"]);
});
