import {
  formatCost,
  formatDateTime,
  SCORE_MEASURES,
  STAGE_LABELS,
  STAGE_TONES,
} from "./labels";
import type { Proposal, Round } from "./rounds";
import { StatusPill } from "./StatusPill";

/** The change the round tried, or the last one it was offered. */
function triedChange(round: Round): Proposal | undefined {
  const changes = round.proposals.filter((one) => one.kind === "change");
  return changes.find((one) => one.approved) ?? changes.at(-1);
}

function VersionTried({ round }: Readonly<{ round: Round }>) {
  const change = triedChange(round);
  if (round.tried_version === null)
    return <span className="muted">No version tried</span>;
  return (
    <>
      <a href={`#/configuration/${String(round.tried_version)}`}>
        Version {round.tried_version}
      </a>
      <div className="mono muted nowrap">{change?.model}</div>
      <div className="muted">Effort {change?.effort}</div>
    </>
  );
}

function HeldOut({ round }: Readonly<{ round: Round }>) {
  const { before, after } = round;
  if (!before || !after) return <span className="muted">Not compared</span>;
  return (
    <ul className="plain">
      {SCORE_MEASURES.map((measure) => (
        <li key={measure.label} className="nowrap">
          <span className="muted">{measure.short} </span>
          <span className="mono">
            {measure.value(before)} to {measure.value(after)}
          </span>
        </li>
      ))}
    </ul>
  );
}

function Outcome({ round }: Readonly<{ round: Round }>) {
  return (
    <>
      {round.kept === null ? (
        <StatusPill tone={STAGE_TONES[round.stage]}>
          {STAGE_LABELS[round.stage]}
        </StatusPill>
      ) : (
        <StatusPill tone={round.kept ? "cerulean" : "raspberry"}>
          {round.kept ? "Kept" : "Rolled back"}
        </StatusPill>
      )}
      <div>{round.why ?? round.ending}</div>
    </>
  );
}

const KINDS = { change: "change", recipe: "recipe" } as const;

function decided(proposal: Proposal): string {
  const what = `${KINDS[proposal.kind]} ${String(proposal.number)}`;
  if (proposal.approved === null) return `Waiting on ${what}`;
  const verb = proposal.approved ? "approved" : "rejected";
  const when = proposal.decided_at ? formatDateTime(proposal.decided_at) : "";
  const reason = proposal.rejection ? `: ${proposal.rejection}` : "";
  return `${String(proposal.decided_by)} ${verb} ${what}, ${when}${reason}`;
}

function RoundRow({ round }: Readonly<{ round: Round }>) {
  return (
    <tr>
      <td>
        <div className="nowrap">{formatDateTime(round.started_at)}</div>
        <div className="muted nowrap">By {round.started_by}</div>
        <div className="muted nowrap">
          Recipe version {round.recipe_version}
        </div>
      </td>
      <td>
        <VersionTried round={round} />
      </td>
      <td>{triedChange(round)?.reason}</td>
      <td>
        <HeldOut round={round} />
      </td>
      <td>
        <Outcome round={round} />
      </td>
      <td>
        <ul className="plain">
          {round.proposals.map((proposal) => (
            <li key={proposal.number}>{decided(proposal)}</li>
          ))}
        </ul>
      </td>
      <td className="amount mono">{formatCost(round.cost)}</td>
    </tr>
  );
}

/** Every round, newest first. */
export function RoundsTable({ rounds }: Readonly<{ rounds: Round[] }>) {
  return (
    <div className="scroll">
      <table className="panel queue rounds" aria-label="Rounds">
        <thead>
          <tr>
            <th>Round</th>
            <th>Version tried</th>
            <th>Improver&apos;s reason</th>
            <th>Held-out, before to after</th>
            <th>Verdict</th>
            <th>Decisions</th>
            <th className="amount">Cost</th>
          </tr>
        </thead>
        <tbody>
          {rounds.map((round) => (
            <RoundRow key={round.round_id} round={round} />
          ))}
        </tbody>
      </table>
    </div>
  );
}
