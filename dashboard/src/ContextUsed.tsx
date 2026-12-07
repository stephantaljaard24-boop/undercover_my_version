import type { Step, StepSource } from "./api";
import { formatDate } from "./labels";

/** What the agent looked up in each file of the context layer, each once. */
function lookupsByFile(steps: Step[]): Map<string, [StepSource, string[]]> {
  const files = new Map<string, [StepSource, string[]]>();
  for (const step of steps) {
    if (step.kind !== "lookup" || !step.source) continue;
    const entry = files.get(step.source.file) ?? [step.source, []];
    if (!entry[1].includes(step.text)) entry[1].push(step.text);
    files.set(step.source.file, entry);
  }
  return files;
}

export function ContextUsed({ steps }: Readonly<{ steps: Step[] }>) {
  const files = lookupsByFile(steps);
  return (
    <section className="panel card" aria-label="Context used">
      <h2>Context used</h2>
      {files.size === 0 ? (
        <p className="muted">Nothing looked up yet.</p>
      ) : (
        [...files.entries()].map(([file, [source, lookups]]) => (
          <div key={file} className="context-file">
            <h3 className="mono">{file}</h3>
            <p className="muted small">
              {source.system}, owned by {source.owner}, reviewed{" "}
              {formatDate(source.reviewed)}
            </p>
            <ul className="context-used">
              {lookups.map((lookup) => (
                <li key={lookup}>{lookup}</li>
              ))}
            </ul>
          </div>
        ))
      )}
    </section>
  );
}
