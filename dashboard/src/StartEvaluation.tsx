import { useId, useState } from "react";
import { SET_LABELS } from "./labels";
import { SET_NAMES, startEvaluation } from "./runs";
import type { SetName } from "./runs";
import { StartForm } from "./StartForm";

/** Start an evaluation of a labelled set, whole or just its tiny claims. */
export function StartEvaluation({
  onStarted,
}: Readonly<{ onStarted: () => void }>) {
  const [setName, setSetName] = useState<SetName>("evaluation");
  const [tiny, setTiny] = useState(false);
  const setField = useId();
  const claimsField = useId();

  return (
    <StartForm
      title="Start an evaluation"
      action="Start evaluation"
      start={(agents) => startEvaluation(setName, tiny, agents)}
      onStarted={onStarted}
    >
      <div className="field">
        <label htmlFor={setField}>Set</label>
        <select
          id={setField}
          value={setName}
          onChange={(event) => {
            setSetName(event.target.value as SetName);
          }}
        >
          {SET_NAMES.map((name) => (
            <option key={name} value={name}>
              {SET_LABELS[name]}
            </option>
          ))}
        </select>
      </div>
      <div className="field">
        <label htmlFor={claimsField}>Claims</label>
        <select
          id={claimsField}
          value={tiny ? "tiny" : "all"}
          onChange={(event) => {
            setTiny(event.target.value === "tiny");
          }}
        >
          <option value="all">All 25 claims</option>
          <option value="tiny">Tiny: 5 claims</option>
        </select>
      </div>
    </StartForm>
  );
}
