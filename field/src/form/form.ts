import type { Encounter } from "../encounter.ts";
import type { Choice, FieldData } from "../field-data.ts";
import { part } from "../page.ts";

type Given = Omit<Encounter, "id" | "shift" | "recordedBy" | "recordedAt">;

/** The single screen of the app. Only the area is required (R01). */
export class EncounterForm {
  readonly #form = part<HTMLFormElement>("encounter");
  /** The area that came from the position, while the worker has not chosen another one. */
  #suggested: number | null = null;
  readonly #quantities = new Map<number, number>();

  constructor(onSave: (given: Given) => Promise<void>) {
    this.#form.addEventListener("submit", (event) => {
      event.preventDefault();
      const given = this.#read();
      if (given) void onSave(given);
    });
    this.#form.addEventListener("change", (event) => {
      this.#showHint();
      if ((event.target as HTMLInputElement).name === "area") {
        this.#suggested = null;
        part("area-suggested").hidden = true;
        part("area-missing").hidden = true;
      }
    });
  }

  /** Draws the lists again, for example after they changed in the office. Keeps the chosen area. */
  show(data: FieldData): void {
    const area = this.#value("area");
    part("areas").replaceChildren(...data.areas.map((choice) => areaButton(choice)));
    if (area) this.chooseArea(Number(area));
    this.#quantities.clear();
    part("services").replaceChildren(...data.services.map((choice) => this.#serviceRow(choice)));
    part("referral").replaceChildren(
      new Option("No referral", ""),
      ...data.partners.map((partner) => new Option(partner.name, String(partner.id))),
    );
    this.#form.hidden = false;
  }

  /** Marks the area where the phone seems to be. Never replaces a choice made by hand. */
  suggestArea(id: number | null): void {
    const chosen = this.#value("area");
    if (id === null || (chosen && Number(chosen) !== this.#suggested)) return;
    this.#suggested = id;
    this.chooseArea(id);
    part("area-suggested").hidden = false;
  }

  chooseArea(id: number): void {
    const input = this.#form.querySelector<HTMLInputElement>(`input[name=area][value="${id}"]`);
    if (input) input.checked = true;
  }

  /** Prepares the next encounter. The area stays, because the next person is usually nearby. */
  clear(): void {
    const area = this.#value("area");
    this.#form.reset();
    if (area) this.chooseArea(Number(area));
    for (const id of [...this.#quantities.keys()]) this.#give(id, 0);
    part<HTMLDetailsElement>("more").open = false;
    this.#showHint();
    window.scrollTo({ top: 0 });
  }

  #read(): Given | null {
    const area = this.#value("area");
    part("area-missing").hidden = area !== "";
    if (!area) {
      part("area-legend").scrollIntoView();
      return null;
    }
    const known = this.#value("who") === "known";
    const referral = this.#value("referral");
    return {
      area: Number(area),
      services: [...this.#quantities]
        .filter(([, quantity]) => quantity > 0)
        .map(([type, quantity]) => ({ type, quantity })),
      note: this.#value("note").trim(),
      clientHint: known ? this.#value("hint").trim() : "",
      followUp: this.#value("follow-up") === "yes",
      referral: referral ? Number(referral) : null,
    };
  }

  #value(name: string): string {
    return String(new FormData(this.#form).get(name) ?? "");
  }

  #showHint(): void {
    part("hint-field").hidden = this.#value("who") !== "known";
  }

  #serviceRow(service: Choice): HTMLElement {
    const row = document.createElement("div");
    row.className = "service";
    row.dataset["service"] = String(service.id);

    const add = document.createElement("button");
    add.type = "button";
    add.className = "choice";
    add.addEventListener("click", () => this.#give(service.id, this.#quantity(service.id) + 1));
    const name = document.createElement("span");
    name.textContent = service.name;
    const count = document.createElement("strong");
    add.append(name, " ", count);

    const less = document.createElement("button");
    less.type = "button";
    less.className = "less";
    less.textContent = "−";
    less.setAttribute("aria-label", `One less: ${service.name}`);
    less.addEventListener("click", () => {
      this.#give(service.id, this.#quantity(service.id) - 1);
      if (less.hidden) add.focus();
    });

    row.append(add, less);
    this.#quantities.set(service.id, 0);
    updateRow(row, 0);
    return row;
  }

  #quantity(service: number): number {
    return this.#quantities.get(service) ?? 0;
  }

  #give(service: number, quantity: number): void {
    const allowed = Math.min(99, Math.max(0, quantity));
    this.#quantities.set(service, allowed);
    const row = part("services").querySelector<HTMLElement>(`[data-service="${service}"]`);
    if (row) updateRow(row, allowed);
  }
}

function updateRow(row: HTMLElement, quantity: number): void {
  const [add, less] = row.querySelectorAll("button");
  const count = row.querySelector("strong");
  // The number is written, so that nothing depends on the colour alone.
  if (count) count.textContent = quantity ? `× ${quantity}` : "";
  add?.classList.toggle("chosen", quantity > 0);
  if (less) less.hidden = quantity === 0;
}

function areaButton(area: Choice): HTMLElement {
  const label = document.createElement("label");
  label.className = "choice";
  const input = document.createElement("input");
  input.type = "radio";
  input.name = "area";
  input.value = String(area.id);
  label.append(input, area.name);
  return label;
}
