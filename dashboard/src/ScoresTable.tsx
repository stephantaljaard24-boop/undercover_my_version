import { SCORE_MEASURES } from "./labels";
import type { Scores } from "./versions";

/** A new version's held-out scores beside those it was compared with. */
export function ScoresTable({
  before,
  after,
}: Readonly<{ before: Scores | null; after: Scores | null }>) {
  return (
    <table className="grid scores" aria-label="Held-out scores">
      <thead>
        <tr>
          <th>Held-out score</th>
          <th className="amount">Before</th>
          <th className="amount">After</th>
        </tr>
      </thead>
      <tbody>
        {SCORE_MEASURES.map((measure) => (
          <tr key={measure.label}>
            <td>{measure.label}</td>
            <td className="amount mono">
              {before ? measure.value(before) : "None"}
            </td>
            <td className="amount mono">
              {after ? measure.value(after) : "None"}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
