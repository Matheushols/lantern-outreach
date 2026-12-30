/** An encounter as the server reads it. There is no field for a position, on purpose (R06). */
export interface Encounter {
  id: string;
  shift: number;
  area: number;
  recordedBy: number;
  recordedAt: string;
  services: { type: number; quantity: number }[];
  note: string;
  clientHint: string;
  followUp: boolean;
  referral: number | null;
}
