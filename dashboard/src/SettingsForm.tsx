import { useId, useState } from "react";
import type { SyntheticEvent } from "react";
import { ConfirmDialog } from "./ConfirmDialog";
import { useMe } from "./me";
import { NotAllowed } from "./NotAllowed";
import {
  APPROVAL_LIMIT,
  changesBetween,
  FIELDS,
  FLOORS,
  MEASURE_NAMES,
  MEASURE_ORDER,
  marginField,
  problemWith,
  ROUNDS,
  settingsFrom,
  typedOf,
} from "./settingFields";
import type { Field, FieldId, Typed } from "./settingFields";
import { saveSettings } from "./settings";
import type { Settings } from "./settings";
import { useAction } from "./useAction";

interface Typing {
  typed: Typed;
  locked: boolean;
  onType: (id: FieldId, value: string) => void;
}

function NumberInput({
  field,
  typing,
}: Readonly<{ field: Field; typing: Typing }>) {
  const note = useId();
  const value = typing.typed[field.id];
  const problem = problemWith(field, value);
  return (
    <span className="setting-input">
      <span className="with-unit">
        {field.kind === "dollars" && <span className="muted prefix">$</span>}
        {/* A text box, so that the decimal point is shown as it is typed. */}
        <input
          type="text"
          inputMode="decimal"
          aria-label={field.label}
          aria-invalid={problem !== null}
          aria-describedby={problem ? note : undefined}
          disabled={typing.locked}
          value={value}
          onChange={(event) => {
            typing.onType(field.id, event.target.value);
          }}
        />
        {field.unit && <span className="muted small">{field.unit}</span>}
      </span>
      {problem && (
        <span id={note} className="small error">
          {problem}
        </span>
      )}
    </span>
  );
}

function Rows({
  fields,
  typing,
}: Readonly<{ fields: Field[]; typing: Typing }>) {
  return (
    <div className="setting-rows">
      {fields.map((field) => (
        <div key={field.id} className="setting-row">
          <span>{field.label}</span>
          <NumberInput field={field} typing={typing} />
        </div>
      ))}
    </div>
  );
}

function Margins({ typing }: Readonly<{ typing: Typing }>) {
  return (
    <table className="grid margins" aria-label="Noise and tolerance">
      <thead>
        <tr>
          <th>Measure</th>
          <th>Noise: better by more than this counts</th>
          <th>Tolerance: worse by more than this rolls back</th>
        </tr>
      </thead>
      <tbody>
        {MEASURE_ORDER.map((measure) => (
          <tr key={measure}>
            <td>{MEASURE_NAMES[measure]}</td>
            <td>
              <NumberInput
                field={marginField("noise", measure)}
                typing={typing}
              />
            </td>
            <td>
              <NumberInput
                field={marginField("tolerance", measure)}
                typing={typing}
              />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/**
 * Every setting a handler can change. Saving asks for confirmation first, and a
 * handler who may not change them is told why.
 */
export function SettingsForm({
  settings,
  onSaved,
}: Readonly<{ settings: Settings; onSaved: () => void }>) {
  const me = useMe();
  const [typed, setTyped] = useState(() => typedOf(settings));
  const [asking, setAsking] = useState(false);
  const { busy, problem, run } = useAction();
  const typing: Typing = {
    typed,
    locked: !me.can_approve_over_limit,
    onType: (id, value) => {
      setTyped((before) => ({ ...before, [id]: value }));
    },
  };
  const valid = FIELDS.every(
    (field) => problemWith(field, typed[field.id]) === null,
  );
  const wanted = valid ? settingsFrom(typed) : settings;
  const changes = changesBetween(settings, wanted);

  function ask(event: SyntheticEvent) {
    event.preventDefault();
    setAsking(true);
  }

  return (
    <form aria-label="Settings" onSubmit={ask}>
      {typing.locked && <NotAllowed action="change the settings" />}
      <section className="panel card">
        <h2>Payments</h2>
        <p className="muted small">
          A payout over the approval limit waits for a handler&apos;s sign-off.
          A new limit applies to the decisions recorded after it.
        </p>
        <Rows fields={[APPROVAL_LIMIT]} typing={typing} />
      </section>
      <section className="panel card">
        <h2>Business objectives</h2>
        <p className="muted small">
          A new version of the agent&apos;s configuration is kept only if its
          held-out scores meet both.
        </p>
        <Rows fields={FLOORS} typing={typing} />
      </section>
      <section className="panel card">
        <h2>What counts as a change</h2>
        <Margins typing={typing} />
      </section>
      <section className="panel card">
        <h2>Rounds of improvement</h2>
        <p className="muted small">
          A round works to these settings as they stand when it starts.
        </p>
        <Rows fields={ROUNDS} typing={typing} />
      </section>
      {!typing.locked && (
        <div className="actions">
          {changes.length === 0 && (
            <span className="muted small">
              {valid
                ? "No changes to save."
                : "Correct the marked values to save."}
            </span>
          )}
          <button
            type="submit"
            className="button"
            disabled={changes.length === 0}
          >
            Save settings
          </button>
        </div>
      )}
      {asking && (
        <ConfirmDialog
          title="Save these settings?"
          action="Save"
          busy={busy}
          problem={problem}
          onCancel={() => {
            setAsking(false);
          }}
          onConfirm={() => {
            run(() => saveSettings(wanted).then(onSaved));
          }}
        >
          <ul>
            {changes.map((change) => (
              <li key={change}>{change}</li>
            ))}
          </ul>
        </ConfirmDialog>
      )}
    </form>
  );
}
