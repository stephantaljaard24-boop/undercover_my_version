import { useCallback, useState } from "react";
import { DiffView } from "./DiffView";
import { formatDateTime } from "./labels";
import { LoadState } from "./LoadState";
import { usePolling } from "./usePolling";
import { fetchRecipeDiff } from "./versions";
import type { Recipe } from "./versions";

const once = () => null;

/** What a version of the recipe changed from the one before it. */
function RecipeChanges({ version }: Readonly<{ version: number }>) {
  const load = useCallback(() => fetchRecipeDiff(version), [version]);
  const { data, problem } = usePolling(load, once);
  if (!data) return <LoadState what="the recipe" problem={problem} />;
  return (
    <>
      <h3>
        {data.based_on === null
          ? `Recipe version ${String(version)}, the first`
          : `Recipe version ${String(version)}: changed from version ${String(data.based_on)}`}
      </h3>
      <DiffView lines={data.lines} label="The recipe" />
    </>
  );
}

/** Every version of the recipe, newest first, each opened in the same diff view. */
export function RecipeHistory({ recipes }: Readonly<{ recipes: Recipe[] }>) {
  const [chosen, setChosen] = useState<number | null>(null);
  const shown = chosen ?? recipes.at(0)?.version;
  return (
    <section className="panel card" aria-label="Recipe versions">
      <h2>The improver&apos;s recipe</h2>
      <table className="grid" aria-label="Recipes">
        <thead>
          <tr>
            <th>Version</th>
            <th>Reason</th>
            <th>Approved by</th>
            <th>When</th>
          </tr>
        </thead>
        <tbody>
          {recipes.map((recipe) => (
            <tr key={recipe.version}>
              <td className="nowrap">
                <button
                  type="button"
                  className="button quiet small"
                  aria-pressed={recipe.version === shown}
                  onClick={() => {
                    setChosen(recipe.version);
                  }}
                >
                  Version {recipe.version}
                </button>
                {recipe.version === shown && (
                  <div className="muted small">Shown below</div>
                )}
              </td>
              <td>{recipe.reason}</td>
              <td className="nowrap">
                {recipe.approved_by ?? "Starting recipe"}
              </td>
              <td className="nowrap">{formatDateTime(recipe.created_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {shown !== undefined && <RecipeChanges key={shown} version={shown} />}
    </section>
  );
}
