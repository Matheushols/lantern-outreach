import { suggestArea } from "./areas/suggest-area.ts";
import { type FieldData, loadFieldData, savedFieldData } from "./field-data.ts";
import { EncounterForm } from "./form/form.ts";
import { part } from "./page.ts";
import { add, all } from "./queue/queue.ts";
import { importServerKey, seal } from "./sealing/seal.ts";

let current: FieldData | null = null;

const form = new EncounterForm(async (given) => {
  const shift = Number(part<HTMLSelectElement>("shift").value);
  if (!current || !shift) return;
  const encounter = {
    id: crypto.randomUUID(),
    shift,
    recordedBy: current.user.id,
    recordedAt: new Date().toISOString(),
    ...given,
  };
  const { sealingKey, user } = current;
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
});

async function showWaiting(before = ""): Promise<void> {
  const { length } = await all();
  part("status").textContent = `${before}${length ? `${length} waiting` : "Everything was sent"}`;
}

function show(data: FieldData): void {
  current = data;
  part("user").textContent = data.user.name;
  part("no-shift").hidden = data.shifts.length > 0;
  part("shift").replaceChildren(
    ...data.shifts.map((shift) => new Option(shift.name, String(shift.id))),
  );
  if (data.shifts.length === 0) return;
  form.show(data);
  void lookAround();
}

async function lookAround(): Promise<void> {
  if (current) form.suggestArea(await suggestArea(current.areas));
}

async function start(): Promise<void> {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/field/service-worker.js", { scope: "/field/" }).catch(() => {
      part("no-offline").hidden = false;
    });
  }
  // Asks the phone not to delete the records when it needs space.
  void navigator.storage?.persist?.();
  await showWaiting();
  // The app opens at once with what it has, even if the session ended in the middle of a shift.
  const saved = await savedFieldData();
  if (saved) show(saved);
  const loaded = await loadFieldData();
  part("sign-in").hidden = loaded.state !== "signed-out";
  if (loaded.state === "ready") show(loaded.data);
}

void start();
