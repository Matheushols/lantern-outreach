import { loadFieldData } from "./field-data.ts";
import { part } from "./page.ts";

async function start(): Promise<void> {
  const loaded = await loadFieldData();
  part("sign-in").hidden = loaded.state !== "signed-out";
  if (loaded.state === "ready") {
    const [shift] = loaded.data.shifts;
    part("shift-name").textContent = shift?.name ?? "";
    part("no-shift").hidden = shift !== undefined;
  }
}

void start();
