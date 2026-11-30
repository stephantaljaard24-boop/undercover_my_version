import { useCallback } from "react";
import { DiffView } from "./DiffView";
import {
  formatDateTime,
  PART_LABELS,
  SCORE_MEASURES,
  STANDING_LABELS,
  STANDING_TONES,
} from "./labels";
import { LoadState } from "./LoadState";
import { PageHeader } from "./PageHeader";
import { StatusPill } from "./StatusPill";
import { usePolling } from "./usePolling";
import { fetchVersionDiff, fetchVersions } from "./versions";
import type { Scores, Version, VersionDiff } from "./versions";

const VERSIONS_POLL_MS = 5000;

function keepPolling(): number {
  return VERSIONS_POLL_MS;
}

function Standing({ version }: Readonly<{ version: Version }>) {
  return (
    <StatusPill tone={STANDING_TONES[version.standing]}>
      {STANDING_LABELS[version.standing]}
    </StatusPill>
  );
}

function Current({ version }: Readonly<{ version: Version }>) {
  return (
    <section className="panel card" aria-label="Current version">
      <h2>
        Version {version.version} <Standing version={version} />
      </h2>
      <dl>
        <dt>Model</dt>
        <dd className="mono">{version.model}</dd>
        <dt>Reasoning effort</dt>
        <dd>{version.effort}</dd>
        <dt>Why it was made</dt>
        <dd>{version.reason}</dd>
        <dt>Approved by</dt>
        <dd>{version.approved_by ?? "Starting version"}</dd>
      </dl>
      <h3>Instructions</h3>
      <pre className="instructions">{version.instructions}</pre>
    </section>
  );
}

function HeldOut({ scores }: Readonly<{ scores: Scores | null }>) {
  if (scores === null)
    return <span className="muted">No round has scored it.</span>;
  return (
    <ul className="figures one-score">
      {SCORE_MEASURES.map((measure) => (
        <li key={measure.label}>
          <span className="muted">{measure.short} </span>
          <span className="mono">{measure.value(scores)}</span>
        </li>
      ))}
    </ul>
  );
}

function VersionRow({
  version,
  selected,
}: Readonly<{ version: Version; selected: boolean }>) {
  const number = String(version.version);
  return (
    <tr aria-current={selected ? "true" : undefined}>
      <td className="nowrap">
        <a className="stretched" href={`#/configuration/${number}`}>
          Version {number}
        </a>
        {selected && <div className="muted small">Shown below</div>}
      </td>
      <td>
        <Standing version={version} />
      </td>
      <td>
        <div className="mono small nowrap">{version.model}</div>
        <div className="muted small">Effort {version.effort}</div>
      </td>
      <td>{version.changed.map((part) => PART_LABELS[part]).join(", ")}</td>
      <td>{version.reason}</td>
      <td>
        <HeldOut scores={version.held_out} />
      </td>
      <td className="history">
        <div>{version.proposed_by && `${version.proposed_by} proposed it`}</div>
        <div>{version.approved_by && `${version.approved_by} approved it`}</div>
        <div className="muted small">{formatDateTime(version.created_at)}</div>
      </td>
    </tr>
  );
}

function Versions({
  versions,
  selected,
}: Readonly<{ versions: Version[]; selected: number }>) {
  return (
    <div className="scroll">
      <table className="queue" aria-label="Versions">
        <thead>
          <tr>
            <th>Version</th>
            <th>Status</th>
            <th>Model</th>
            <th>Changed</th>
            <th>Reason</th>
            <th>Held-out scores</th>
            <th>History</th>
          </tr>
        </thead>
        <tbody>
          {versions.map((version) => (
            <VersionRow
              key={version.version}
              version={version}
              selected={version.version === selected}
            />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ChangedFields({ diff }: Readonly<{ diff: VersionDiff }>) {
  const fields = [
    ["Model", diff.model_before, diff.model_after],
    ["Reasoning effort", diff.effort_before, diff.effort_after],
  ] as const;
  return (
    <dl>
      {fields.map(([label, before, after]) => (
        <div key={label} className="row">
          <dt>{label}</dt>
          <dd>
            {before === after
              ? `${after} (unchanged)`
              : `${before} to ${after}`}
          </dd>
        </div>
      ))}
    </dl>
  );
}

const once = () => null;

/** What one version changed from the version it was proposed from. */
function Changes({ version }: Readonly<{ version: number }>) {
  const load = useCallback(() => fetchVersionDiff(version), [version]);
  const { data, problem } = usePolling(load, once);
  if (!data) return <LoadState what="the changes" problem={problem} />;
  const title =
    data.based_on === null
      ? `Version ${String(version)} is the first, so it changed nothing`
      : `Version ${String(version)}: changed from version ${String(data.based_on)}`;
  return (
    <section className="panel card" aria-label="What the version changed">
      <h2>{title}</h2>
      {data.based_on !== null && (
        <>
          <ChangedFields diff={data} />
          <h3>Instructions</h3>
          <DiffView lines={data.lines} label="Changes to the instructions" />
        </>
      )}
    </section>
  );
}

/** The versions of the claim agent's configuration. `version` is the one opened. */
export function ConfigurationPage({
  version,
}: Readonly<{ version: number | null }>) {
  const { data, problem } = usePolling(fetchVersions, keepPolling);
  const current = data?.find((one) => one.standing === "current");
  return (
    <>
      <PageHeader
        title="Configuration"
        purpose="The claim agent's instructions, model and reasoning effort, in versions. A dispatch and an evaluation use the current one."
      />
      {data && current ? (
        <>
          <Current version={current} />
          <section className="panel card">
            <h2>Every version</h2>
            <Versions versions={data} selected={version ?? current.version} />
          </section>
          <Changes
            key={version ?? current.version}
            version={version ?? current.version}
          />
        </>
      ) : (
        <LoadState what="the configuration" problem={problem} />
      )}
    </>
  );
}
