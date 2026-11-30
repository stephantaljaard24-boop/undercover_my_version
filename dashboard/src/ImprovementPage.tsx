import { LoadState } from "./LoadState";
import { PageHeader } from "./PageHeader";
import { ProposalPanel } from "./ProposalPanel";
import { RecipeHistory } from "./RecipeHistory";
import { RoundPanel } from "./RoundPanel";
import { fetchRounds, isOpen, isWaiting, waitingProposal } from "./rounds";
import type { Round } from "./rounds";
import { RoundsTable } from "./RoundsTable";
import { ScoreChart } from "./ScoreChart";
import { fetchSettings } from "./settings";
import { usePolling } from "./usePolling";
import { fetchRecipes, fetchVersions } from "./versions";

// While a round works, the page follows it closely.
const WORKING_POLL_MS = 2000;
const IDLE_POLL_MS = 5000;

async function loadImprovement() {
  const [rounds, versions, recipes, view] = await Promise.all([
    fetchRounds(),
    fetchVersions(),
    fetchRecipes(),
    fetchSettings(),
  ]);
  return { rounds, versions, recipes, floors: view.settings.floors };
}

function pollDelay({ rounds }: { rounds: Round[] }): number {
  const working = rounds.some((round) => isOpen(round) && !isWaiting(round));
  return working ? WORKING_POLL_MS : IDLE_POLL_MS;
}

export function ImprovementPage() {
  const { data, problem, reload } = usePolling(loadImprovement, pollDelay);
  const latest = data?.rounds[0];
  const proposal = latest ? waitingProposal(latest) : null;
  return (
    <>
      <PageHeader
        title="Improvement"
        purpose="The improver proposes changes to the claim agent, a handler approves them, and each new version is kept or rolled back on the held-out claims."
      />
      {data ? (
        <>
          <RoundPanel round={latest} onChange={reload} />
          {latest && proposal && (
            <ProposalPanel
              key={`${latest.round_id}-${String(proposal.number)}`}
              roundId={latest.round_id}
              proposal={proposal}
              onDecided={reload}
            />
          )}
          <ScoreChart versions={data.versions} floors={data.floors} />
          <section className="panel card">
            <h2>Rounds</h2>
            {data.rounds.length === 0 ? (
              <p className="muted">
                No rounds yet. Each one you start is recorded here.
              </p>
            ) : (
              <RoundsTable rounds={data.rounds} />
            )}
          </section>
          <RecipeHistory recipes={data.recipes} />
        </>
      ) : (
        <LoadState what="the rounds" problem={problem} />
      )}
    </>
  );
}
