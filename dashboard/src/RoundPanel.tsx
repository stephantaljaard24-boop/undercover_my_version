import { useState } from "react";
import { ConfirmDialog } from "./ConfirmDialog";
import {
  formatCost,
  formatDateTime,
  STAGE_LABELS,
  STAGE_TONES,
} from "./labels";
import { useMe } from "./me";
import { formatCents } from "./money";
import { NotAllowed } from "./NotAllowed";
import { isOpen, startRound, stopRound } from "./rounds";
import type { Round, Stage } from "./rounds";
import { ScoresTable } from "./ScoresTable";
import { limitsByMeasure } from "./settingFields";
import { StatusPill } from "./StatusPill";
import { Total } from "./Total";
import { useAction } from "./useAction";

// The stages in the order a round goes through them, before it ends.
const STEPS: Stage[] = [
  "first_evaluations",
  "improving",
  "change_waiting",
  "evaluating",
  "verdict",
  "recipe_waiting",
];
// The stages that count their three evaluations as they start.
const COUNTED: Stage[] = ["first_evaluations", "evaluating"];

/** Whether an ended round got through a stage, from what it recorded. */
function wasDone(round: Round, stage: Stage): boolean {
  const decided = (kind: "change" | "recipe") =>
    round.proposals.some((one) => one.kind === kind && one.approved !== null);
  if (stage === "change_waiting") return decided("change");
  if (stage === "recipe_waiting") return decided("recipe");
  if (stage === "evaluating" || stage === "verdict") return round.kept !== null;
  return round.stage === "finished" || round.proposals.length > 0;
}

/** What a stage says under its name: done, being worked, or still to come. */
function stateOf(round: Round, stage: Stage): string {
  if (stage === round.stage) {
    if (!isOpen(round)) return "";
    if (!COUNTED.includes(stage)) return "Now";
    return `Now: ${String(Math.max(round.progress, 1))} of 3`;
  }
  if (isOpen(round)) {
    // The end is not among the steps, and is always still to come.
    const at = STEPS.indexOf(stage);
    return at !== -1 && at < STEPS.indexOf(round.stage) ? "Done" : "Next";
  }
  return wasDone(round, stage) ? "Done" : "Not done";
}

/** Where a round is, among the stages it can be at. */
function Stages({ round }: Readonly<{ round: Round }>) {
  const end: Stage = round.stage === "stopped" ? "stopped" : "finished";
  const steps = [...STEPS, end];
  return (
    <ol className="stages" aria-label="Where the round is">
      {steps.map((stage) => (
        <li
          key={stage}
          aria-current={stage === round.stage ? "step" : undefined}
        >
          <span>{STAGE_LABELS[stage]}</span>
          {/* Always there, so that nothing moves as it changes. */}
          <span className="stage-state">{stateOf(round, stage)}</span>
        </li>
      ))}
    </ol>
  );
}

/** Start a round when none is open. It acts at once. */
function Start({ onStarted }: Readonly<{ onStarted: () => void }>) {
  const me = useMe();
  const { busy, problem, run } = useAction();
  if (!me.can_approve_over_limit) return <NotAllowed action="start a round" />;
  return (
    <div className="round-actions">
      <button
        type="button"
        className="button"
        disabled={busy}
        onClick={() => {
          run(() => startRound().then(onStarted));
        }}
      >
        Start a round
      </button>
      {problem && (
        <p className="error" role="alert">
          {problem}
        </p>
      )}
    </div>
  );
}

function Stop({
  round,
  onStopped,
}: Readonly<{ round: Round; onStopped: () => void }>) {
  const me = useMe();
  const [asking, setAsking] = useState(false);
  const { busy, problem, run } = useAction();
  if (!me.can_approve_over_limit)
    return (
      <NotAllowed action="stop this round, or approve or reject its proposals" />
    );
  return (
    <div className="round-actions">
      <button
        type="button"
        className="button quiet"
        onClick={() => {
          setAsking(true);
        }}
      >
        Stop the round
      </button>
      {asking && (
        <ConfirmDialog
          title="Stop this round?"
          action="Stop"
          danger
          busy={busy}
          problem={problem}
          onCancel={() => {
            setAsking(false);
          }}
          onConfirm={() => {
            run(() =>
              stopRound(round.round_id).then(() => {
                setAsking(false);
                onStopped();
              }),
            );
          }}
        >
          <p>
            No more claims or model calls start for it. A version not yet judged
            is rolled back, and a kept version stays current.
          </p>
        </ConfirmDialog>
      )}
    </div>
  );
}

function Facts({ round }: Readonly<{ round: Round }>) {
  const { settings } = round;
  const tried =
    round.tried_version === null
      ? "None yet"
      : `Version ${String(round.tried_version)}`;
  return (
    <dl className="totals">
      <Total
        label={isOpen(round) ? "Cost so far" : "Cost"}
        value={`${formatCost(round.cost)} of ${formatCents(settings.round_limit)}`}
      />
      <Total label="Recipe" value={`Version ${String(round.recipe_version)}`} />
      <Total
        label="Starts from"
        value={`Version ${String(round.base_version)}`}
      />
      <Total label="Version tried" value={tried} />
      <Total label="Claim agents at once" value={String(settings.agents)} />
    </dl>
  );
}

/** The rule the round's new version is judged by. */
function Limits({ round }: Readonly<{ round: Round }>) {
  return (
    <table className="grid limits" aria-label="The round's rule">
      <thead>
        <tr>
          <th>Measure</th>
          <th className="amount">Floor</th>
          <th className="amount">Noise</th>
          <th className="amount">Tolerance</th>
        </tr>
      </thead>
      <tbody>
        {limitsByMeasure(round.settings).map((row) => (
          <tr key={row.name}>
            <td>{row.name}</td>
            <td className="amount mono">{row.floor}</td>
            <td className="amount mono">{row.noise}</td>
            <td className="amount mono">{row.tolerance}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Verdict({ round }: Readonly<{ round: Round }>) {
  if (round.kept === null) return null;
  const version = `Version ${String(round.tried_version)}`;
  return (
    <section className="verdict" aria-label="Verdict">
      <h3>
        {version}{" "}
        <StatusPill tone={round.kept ? "cerulean" : "raspberry"}>
          {round.kept ? "Kept" : "Rolled back"}
        </StatusPill>
      </h3>
      <p>{round.why}</p>
      {(round.before ?? round.after) && (
        <ScoresTable before={round.before} after={round.after} />
      )}
    </section>
  );
}

function Latest({ round }: Readonly<{ round: Round }>) {
  return (
    <>
      <h2>
        {isOpen(round) ? "The open round" : "The latest round"}{" "}
        <StatusPill tone={STAGE_TONES[round.stage]}>
          {STAGE_LABELS[round.stage]}
        </StatusPill>
      </h2>
      <p className="muted small">
        Started by {round.started_by} on {formatDateTime(round.started_at)}.
        {round.ending && ` ${round.ending}`}
      </p>
      <Stages round={round} />
      <Facts round={round} />
      <Limits round={round} />
      <Verdict round={round} />
    </>
  );
}

/** The newest round as it happens, with what a handler may do about it. */
export function RoundPanel({
  round,
  onChange,
}: Readonly<{ round: Round | undefined; onChange: () => void }>) {
  return (
    <section className="panel card" aria-label="Round">
      {round ? (
        <Latest round={round} />
      ) : (
        <p className="muted">
          No rounds yet. Start one to have the improver propose a change to the
          claim agent.
        </p>
      )}
      {round && isOpen(round) ? (
        <Stop round={round} onStopped={onChange} />
      ) : (
        <Start onStarted={onChange} />
      )}
    </section>
  );
}
