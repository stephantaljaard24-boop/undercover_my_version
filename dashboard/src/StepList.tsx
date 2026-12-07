import type { Step } from "./api";

const SECTION_14 = "Claims manual section 14";

const STEP_LABELS: Record<Step["kind"], string> = {
  tool_call: "Tool call",
  tool_result: "Tool result",
  reply: "Reply",
  error: "Error",
  lookup: "Lookup",
  memory_search: "Memory search",
  memory_save: "Memory save",
  refusal: "Refused",
};

/** What a step is called: a refusal says who turned the call or record down. */
function stepLabel(step: Step): string {
  if (step.kind !== "refusal") return STEP_LABELS[step.kind];
  if (step.refused_by === "gateway") return "Refused by the Gateway";
  if (step.text.startsWith(SECTION_14)) return "Record refused";
  return STEP_LABELS.refusal;
}

/** A step's text, with what the model put between double asterisks in bold. */
function Emphasized({ text }: Readonly<{ text: string }>) {
  // Every second part was between asterisks.
  const parts = text.split(/\*\*(.+?)\*\*/).map((words, id) => ({ words, id }));
  return parts.map(({ words, id }) =>
    id % 2 ? <strong key={id}>{words}</strong> : words,
  );
}

/** A tool call is its name, as its route names it, then its arguments. */
function ToolCall({ text }: Readonly<{ text: string }>) {
  const [name = "", ...arguments_] = text.split(" ");
  return (
    <pre>
      <strong>{name}</strong> {arguments_.join(" ")}
    </pre>
  );
}

function Lookup({ step }: Readonly<{ step: Step }>) {
  const { source } = step;
  return (
    <p className="looked-up">
      Looked up {step.text}
      <span className="muted small">
        {" "}
        {source
          ? `in ${source.file}, from ${source.system}`
          : "and found nothing in any file"}
      </span>
    </p>
  );
}

function StepText({ step }: Readonly<{ step: Step }>) {
  if (step.kind === "tool_call") return <ToolCall text={step.text} />;
  if (step.kind === "lookup") return <Lookup step={step} />;
  return (
    <pre>
      <Emphasized text={step.text} />
    </pre>
  );
}

/** Everything the agent did on a claim, step by step, as it happened. */
export function StepList({ steps }: Readonly<{ steps: Step[] }>) {
  return (
    <section className="panel card" aria-label="What the agent did">
      <h2>What the agent did</h2>
      {steps.length === 0 ? (
        <p className="muted">Nothing yet.</p>
      ) : (
        <ol className="steps">
          {steps.map((step) => (
            <li key={step.id} className={`step-${step.kind}`}>
              <span className="step-kind">{stepLabel(step)}</span>
              <StepText step={step} />
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
