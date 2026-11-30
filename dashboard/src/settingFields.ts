/** How each setting is named, typed in and shown. */
import { formatCents, toCents, toDollars } from "./money";
import type { Measure, Settings } from "./settings";

const MEASURE_NAMES: Record<Measure, string> = {
  accuracy: "Accuracy",
  grade: "Judge's grade",
  cost_per_claim: "Cost per claim",
  seconds_per_claim: "Time per claim",
};
export const MEASURE_ORDER = Object.keys(MEASURE_NAMES) as Measure[];

export type Margin = "noise" | "tolerance";
export type FieldId =
  | "approval_limit"
  | "floors.accuracy"
  | "floors.grade"
  | `${Margin}.${Measure}`
  | "round_limit"
  | "agents";

/** What the form holds: each setting as the handler types it. */
export type Typed = Record<FieldId, string>;

/** Money in dollars, a share shown as a percentage, a grade, or a count. */
type Kind = "dollars" | "percent" | "grade" | "count";

export interface Field {
  id: FieldId;
  label: string;
  unit: string;
  kind: Kind;
  /** The range, in the units the handler types. */
  min: number;
  max: number;
}

const percent = { kind: "percent", min: 0, max: 100 } as const;
const grade = { kind: "grade", min: 0, max: 3 } as const;
// A change in cost or time is a fraction of the old value, up to ten times it.
const relative = { kind: "percent", min: 0, max: 1000 } as const;
const MARGIN_INPUTS = {
  accuracy: { ...percent, unit: "points" },
  grade: { ...grade, unit: "grade points" },
  cost_per_claim: { ...relative, unit: "% of the old cost" },
  seconds_per_claim: { ...relative, unit: "% of the old time" },
};

export function marginField(margin: Margin, measure: Measure): Field {
  const name = `${MEASURE_NAMES[measure]}, ${margin}`;
  return {
    id: `${margin}.${measure}`,
    label: name,
    ...MARGIN_INPUTS[measure],
  };
}

export const APPROVAL_LIMIT: Field = {
  id: "approval_limit",
  label: "Approval limit",
  unit: "",
  kind: "dollars",
  min: 0,
  max: 1_000_000,
};
export const FLOORS: Field[] = [
  { id: "floors.accuracy", label: "Accuracy floor", unit: "%", ...percent },
  {
    id: "floors.grade",
    label: "Judge's grade floor",
    unit: "of 3",
    ...grade,
  },
];
export const ROUNDS: Field[] = [
  {
    id: "round_limit",
    label: "Spending limit for each round",
    unit: "",
    kind: "dollars",
    min: 0.01,
    max: 100,
  },
  {
    id: "agents",
    label: "Claim agents at once in a round's evaluations",
    unit: "from 1 to 25",
    kind: "count",
    min: 1,
    max: 25,
  },
];

export const FIELDS: Field[] = [
  APPROVAL_LIMIT,
  ...FLOORS,
  ...MEASURE_ORDER.flatMap((measure) => [
    marginField("noise", measure),
    marginField("tolerance", measure),
  ]),
  ...ROUNDS,
];

export { MEASURE_NAMES };

/** Move a decimal's point, such as "0.15" by 2 places to "15", with no floats. */
export function shiftPoint(value: string, places: number): string {
  const [whole = "", fraction = ""] = value.split(".");
  const point = whole.length + places;
  const zeros = "0".repeat(Math.max(0, 1 - point));
  const digits = (zeros + whole + fraction).padEnd(point, "0");
  const at = point + zeros.length;
  const left = digits.slice(0, at).replace(/^0+(?=\d)/, "");
  let right = digits.slice(at);
  while (right.endsWith("0")) right = right.slice(0, -1);
  return right ? `${left}.${right}` : left;
}

/** How a number may be typed: with a point for decimals, and no sign or comma. */
const TYPED: Record<Kind, RegExp> = {
  dollars: /^\d+(\.\d{1,2})?$/,
  percent: /^\d+(\.\d{1,4})?$/,
  grade: /^\d+(\.\d{1,4})?$/,
  count: /^\d+$/,
};
const FORMS: Record<Kind, string> = {
  dollars: "an amount such as 500 or 0.50",
  percent: "a number such as 15 or 2.5",
  grade: "a number such as 0.15",
  count: "a whole number",
};

/** What is wrong with what was typed for a setting, or null if nothing is. */
export function problemWith(field: Field, value: string): string | null {
  const range = `from ${field.min.toLocaleString("en-US")} to ${field.max.toLocaleString("en-US")}`;
  if (!TYPED[field.kind].test(value))
    return `Enter ${FORMS[field.kind]}, ${range}.`;
  const number = Number(value);
  return number < field.min || number > field.max ? `Enter ${range}.` : null;
}

export function typedOf(settings: Settings): Typed {
  const margins = (["noise", "tolerance"] as const).flatMap((margin) =>
    MEASURE_ORDER.map((measure) => {
      const value = settings[margin][measure];
      const shown = measure === "grade" ? value : shiftPoint(value, 2);
      return [`${margin}.${measure}`, shown] as const;
    }),
  );
  return {
    approval_limit: toDollars(settings.approval_limit),
    "floors.accuracy": shiftPoint(settings.floors.accuracy, 2),
    "floors.grade": settings.floors.grade,
    ...(Object.fromEntries(margins) as Record<`${Margin}.${Measure}`, string>),
    round_limit: toDollars(settings.round_limit),
    agents: String(settings.agents),
  };
}

export function settingsFrom(typed: Typed): Settings {
  const margin = (name: Margin) => ({
    accuracy: shiftPoint(typed[`${name}.accuracy`], -2),
    grade: typed[`${name}.grade`],
    cost_per_claim: shiftPoint(typed[`${name}.cost_per_claim`], -2),
    seconds_per_claim: shiftPoint(typed[`${name}.seconds_per_claim`], -2),
  });
  return {
    approval_limit: toCents(typed.approval_limit),
    floors: {
      accuracy: shiftPoint(typed["floors.accuracy"], -2),
      grade: typed["floors.grade"],
    },
    noise: margin("noise"),
    tolerance: margin("tolerance"),
    round_limit: toCents(typed.round_limit),
    agents: Number(typed.agents),
  };
}

function shown(field: Field, value: string): string {
  if (field.kind === "dollars") return formatCents(toCents(value));
  if (field.kind === "percent") return `${value}%`;
  return value;
}

/** Each measure's floor, noise and tolerance, with their units. */
export function limitsByMeasure({
  floors,
  noise,
  tolerance,
}: Pick<Settings, "floors" | "noise" | "tolerance">) {
  const inUnits: Record<Measure, (value: string) => string> = {
    accuracy: (value) => `${shiftPoint(value, 2)} points`,
    grade: (value) => value,
    cost_per_claim: (value) => `${shiftPoint(value, 2)}%`,
    seconds_per_claim: (value) => `${shiftPoint(value, 2)}%`,
  };
  const floor: Record<Measure, string> = {
    accuracy: `${shiftPoint(floors.accuracy, 2)}%`,
    grade: floors.grade,
    cost_per_claim: "None",
    seconds_per_claim: "None",
  };
  return MEASURE_ORDER.map((measure) => ({
    name: MEASURE_NAMES[measure],
    floor: floor[measure],
    noise: inUnits[measure](noise[measure]),
    tolerance: inUnits[measure](tolerance[measure]),
  }));
}

/** Each setting that differs, in words, such as "Approval limit: ... to ...". */
export function changesBetween(before: Settings, after: Settings): string[] {
  const [old, updated] = [typedOf(before), typedOf(after)];
  return FIELDS.filter((field) => old[field.id] !== updated[field.id]).map(
    (field) =>
      `${field.label}: ${shown(field, old[field.id])} to ${shown(field, updated[field.id])}`,
  );
}
