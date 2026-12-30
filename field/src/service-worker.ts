/// <reference lib="webworker" />
/**
 * Keeps the app itself on the phone, so that it opens without a connection.
 * Only the files of the app are kept. Answers of the server never are.
 */
declare const self: ServiceWorkerGlobalScope & {
  /** Written by the server at the top of this file. */
  LANTERN: { version: string; page: string; files: string[] };
};

const { version, page, files } = self.LANTERN;
const CACHE = `lantern-${version}`;

self.addEventListener("install", (event) => {
  const keep = async (): Promise<void> => {
    const cache = await caches.open(CACHE);
    await cache.addAll([page, ...files].map((url) => new Request(url, { cache: "reload" })));
    await self.skipWaiting();
  };
  event.waitUntil(keep());
});

self.addEventListener("activate", (event) => {
  const clean = async (): Promise<void> => {
    const old = (await caches.keys()).filter((name) => name !== CACHE);
    await Promise.all(old.map((name) => caches.delete(name)));
    await self.clients.claim();
  };
  event.waitUntil(clean());
});

self.addEventListener("fetch", (event) => {
  const { pathname } = new URL(event.request.url);
  if (event.request.method !== "GET" || (pathname !== page && !files.includes(pathname))) return;
  const answer = async (): Promise<Response> =>
    (await caches.match(pathname)) ?? (await fetch(event.request));
  event.respondWith(answer());
});

export {};
