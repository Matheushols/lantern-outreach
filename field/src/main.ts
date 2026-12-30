import { suggestArea } from "./areas/suggest-area.ts";
import { type FieldData, loadFieldData, savedFieldData } from "./field-data.ts";
import { EncounterForm } from "./form/form.ts";
import { part } from "./page.ts";
import { add, all, remove } from "./queue/queue.ts";
import { importServerKey, seal } from "./sealing/seal.ts";
import { postRecords, sendWaiting } from "./sync/sync.ts";

const RETRY_EVERY = 60_000;

let current: FieldData | null = null;

const form = new EncounterForm(async (given) => {
  const shift = Number(part<HTMLSelectElement>("shift").value);
  if (!current || !shift) return;
  const { sealingKey, user } = current;
  const encounter = {
    id: crypto.randomUUID(),
    shift,
    recordedBy: user.id,
    recordedAt: new Date().toISOString(),
    ...given,
  };
  try {
    const sealed = await seal(encounter, await importServerKey(sealingKey));
    await add({ ...sealed, owner: user.id });
  } catch {
    // The form keeps everything, so that the worker can try again or write it down.
    part("not-saved").hidden = false;
    return;
  }
  part("not-saved").hidden = true;
  form.clear();
  await showWaiting("Saved. ");
  void lookAround();
  void synchronise();
});

function show(data: FieldData): void {
  const shifts = JSON.stringify(data.shifts);
  const same = current && JSON.stringify(current) === JSON.stringify(data);
  current = data;
  if (same) return; // drawing it again would erase what is being typed
  part("user").textContent = data.user.name;
  part("no-shift").hidden = data.shifts.length > 0;
  const select = part<HTMLSelectElement>("shift");
  if (select.dataset["shifts"] !== shifts) {
    select.dataset["shifts"] = shifts;
    select.replaceChildren(...data.shifts.map(({ id, name }) => new Option(name, String(id))));
  }
  if (data.shifts.length === 0) return;
  form.show(data);
  void lookAround();
}

async function lookAround(): Promise<void> {
  if (current) form.suggestArea(await suggestArea(current.areas));
}

async function showWaiting(before = ""): Promise<void> {
  const records = await all();
  const others = records.filter(({ owner }) => owner !== current?.user.id).length;
  const text = records.length ? `${records.length} waiting` : "Everything was sent";
  part("status").textContent = before + text;
  part("send").hidden = records.length === 0;
  part("of-others").hidden = !current || others === 0;
}

/** Updates the lists and sends what is waiting. Quietly does nothing without a connection. */
async function synchronise(insist = false): Promise<void> {
  // One at a time, even with the app open twice. A person who asks waits for their turn,
  // because the attempt in progress may fail.
  await navigator.locks.request("sync", { ifAvailable: !insist }, async (lock) => {
    if (!lock) return;
    const loaded = await loadFieldData();
    if (loaded.state !== "offline") {
      part("sign-in").hidden = loaded.state !== "signed-out";
      part("blocked").hidden = loaded.state !== "blocked";
    }
    if (loaded.state === "blocked") part("encounter").hidden = true;
    if (loaded.state !== "ready") return;
    show(loaded.data);
    const { id } = loaded.data.user;
    try {
      const { rejected } = await sendWaiting({
        waiting: async () => (await all()).filter(({ owner }) => owner === id),
        remove,
        send: postRecords,
      });
      if (rejected > 0) part("rejected").hidden = false;
    } catch {
      // The records are still here. The next attempt sends them again.
    }
  });
  await showWaiting();
}

async function start(): Promise<void> {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/field/service-worker.js", { scope: "/field/" }).catch(() => {
      part("no-offline").hidden = false;
    });
  }
  // Asks the phone not to delete the records when it needs space.
  void navigator.storage?.persist?.();
  // The app opens at once with what it has, even if the session ended in the middle of a shift.
  const saved = await savedFieldData();
  if (saved) show(saved);
  await showWaiting();

  window.addEventListener("online", () => void synchronise());
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) void synchronise();
  });
  part("send").addEventListener("click", () => void synchronise(true));
  setInterval(() => void synchronise(), RETRY_EVERY);
  await synchronise();
}

void start();
