import type { DiffLine } from "./versions";

const MARKS: Record<DiffLine["change"], { sign: string; word: string }> = {
  added: { sign: "+", word: "Added:" },
  removed: { sign: "−", word: "Removed:" },
  same: { sign: "", word: "" },
};

function Line({ line }: Readonly<{ line: DiffLine }>) {
  const { sign, word } = MARKS[line.change];
  return (
    <li className={line.change}>
      <span className="sign" aria-hidden="true">
        {sign}
      </span>
      <span>
        {word && <span className="visually-hidden">{word} </span>}
        {line.text}
      </span>
    </li>
  );
}

/** Two texts as one, with the lines added and removed marked in color. */
export function DiffView({
  lines,
  label,
}: Readonly<{ lines: DiffLine[]; label: string }>) {
  const count = (change: DiffLine["change"]) =>
    lines.filter((line) => line.change === change).length;
  return (
    <>
      <p className="diff-key small">
        <span className="added">+ Lines added: {count("added")}</span>
        <span className="removed">− Lines removed: {count("removed")}</span>
      </p>
      <ol className="diff" aria-label={label}>
        {lines
          .map((line, id) => ({ ...line, id }))
          .map((line) => (
            <Line key={line.id} line={line} />
          ))}
      </ol>
    </>
  );
}
