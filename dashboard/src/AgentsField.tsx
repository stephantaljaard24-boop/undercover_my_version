import { MAX_AGENTS } from "./runs";

/** How many claim agents work at once in a run. */
export function AgentsField({
  value,
  onChange,
}: Readonly<{ value: string; onChange: (value: string) => void }>) {
  return (
    <label className="field">
      Claim agents at once
      <input
        type="number"
        inputMode="numeric"
        min={1}
        max={MAX_AGENTS}
        step={1}
        required
        value={value}
        onChange={(event) => {
          onChange(event.target.value);
        }}
      />
    </label>
  );
}
