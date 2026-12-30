import { suggestArea } from "./areas/suggest-area.ts";
import { type FieldData, loadFieldData, savedFieldData } from "./field-data.ts";
import { EncounterForm } from "./form/form.ts";
import { part } from "./page.ts";
import { importServerKey, type SealedEncounter, seal } from "./sealing/seal.ts";

let current: FieldData | null = null;
const waiting: SealedEncounter[] = [];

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
  waiting.push(await seal(encounter, await importServerKey(current.sealingKey)));
  part("status").textContent = `Saved. ${waiting.length} waiting.`;
  form.clear();
  void lookAround();
});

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
  // The app opens at once with what it has, even if the session ended in the middle of a shift.
  const saved = await savedFieldData();
  if (saved) show(saved);
  const loaded = await loadFieldData();
  part("sign-in").hidden = loaded.state !== "signed-out";
  if (loaded.state === "ready") show(loaded.data);
}

void start();
