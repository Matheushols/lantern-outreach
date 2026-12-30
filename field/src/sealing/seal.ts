import type { Encounter } from "../encounter.ts";

/** An encounter that only the server can read. All binary parts are in Base64. */
export interface SealedEncounter {
  id: string;
  iv: string;
  content: string;
  wrappedKey: string;
}

const RSA = { name: "RSA-OAEP", hash: "SHA-256" };

export function importServerKey(spki: string): Promise<CryptoKey> {
  const bytes = Uint8Array.from(atob(spki), (character) => character.charCodeAt(0));
  return crypto.subtle.importKey("spki", bytes, RSA, false, ["encrypt"]);
}

/** Encrypts an encounter so that only the server can read it. */
export async function seal(encounter: Encounter, serverKey: CryptoKey): Promise<SealedEncounter> {
  const aes = { name: "AES-GCM", length: 256 };
  const contentKey = await crypto.subtle.generateKey(aes, true, ["encrypt"]);
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const encode = (text: string) => new TextEncoder().encode(text);

  const content = await crypto.subtle.encrypt(
    // The id travels outside the envelope. Authenticating it prevents swapping two records.
    { name: "AES-GCM", iv, additionalData: encode(encounter.id) },
    contentKey,
    encode(JSON.stringify(encounter)),
  );
  const rawKey = await crypto.subtle.exportKey("raw", contentKey);
  const wrappedKey = await crypto.subtle.encrypt(RSA, serverKey, rawKey);

  return {
    id: encounter.id,
    iv: base64(iv),
    content: base64(new Uint8Array(content)),
    wrappedKey: base64(new Uint8Array(wrappedKey)),
  };
}

function base64(bytes: Uint8Array): string {
  return btoa(Array.from(bytes, (byte) => String.fromCharCode(byte)).join(""));
}
