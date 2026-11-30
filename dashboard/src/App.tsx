import { fetchMe } from "./api";
import type { Handler } from "./api";
import { ClaimPage } from "./ClaimPage";
import { ConfigurationPage } from "./ConfigurationPage";
import { EvaluationPage } from "./EvaluationPage";
import { ImprovementPage } from "./ImprovementPage";
import { LoadState } from "./LoadState";
import { MeContext } from "./me";
import { QueuePage } from "./QueuePage";
import { useRoute } from "./route";
import type { Route } from "./route";
import { ScoreboardPage } from "./ScoreboardPage";
import { SettingsPage } from "./SettingsPage";
import { signOut, useSignedIn } from "./session";
import { SignInPage } from "./SignInPage";
import { useAction } from "./useAction";
import { usePolling } from "./usePolling";

/** The pages in the header, each with the routes that belong to it. */
const SECTIONS: { label: string; href: string; pages: Route["page"][] }[] = [
  { label: "Queue", href: "#/", pages: ["queue", "claim"] },
  {
    label: "Scoreboard",
    href: "#/scoreboard",
    pages: ["scoreboard", "evaluation"],
  },
  { label: "Improvement", href: "#/improvement", pages: ["improvement"] },
  {
    label: "Configuration",
    href: "#/configuration",
    pages: ["configuration"],
  },
  { label: "Settings", href: "#/settings", pages: ["settings"] },
];

function Header({ route, me }: Readonly<{ route: Route; me: Handler | null }>) {
  const { busy, problem, run } = useAction();
  return (
    <header className="topbar panel">
      <a className="brand" href="#/">
        UnderCover
      </a>
      <span className="tagline">The claims desk</span>
      <nav aria-label="Pages">
        {SECTIONS.map((section) => (
          <a
            key={section.href}
            href={section.href}
            aria-current={
              section.pages.includes(route.page) ? "page" : undefined
            }
          >
            {section.label}
          </a>
        ))}
      </nav>
      <div className="who">
        {me && (
          <p>
            <strong>{me.name}</strong>
            <span className="muted small">{me.role}</span>
          </p>
        )}
        <button
          type="button"
          className="button quiet"
          disabled={busy}
          onClick={() => {
            run(signOut);
          }}
        >
          Sign out
        </button>
        {problem && (
          <p className="small error" role="alert">
            {problem}
          </p>
        )}
      </div>
    </header>
  );
}

function Page({ route }: Readonly<{ route: Route }>) {
  switch (route.page) {
    case "queue":
      return <QueuePage />;
    case "claim":
      return <ClaimPage key={route.claimId} claimId={route.claimId} />;
    case "configuration":
      return <ConfigurationPage version={route.version} />;
    case "settings":
      return <SettingsPage />;
    case "improvement":
      return <ImprovementPage />;
    case "scoreboard":
      return <ScoreboardPage />;
    case "evaluation":
      return <EvaluationPage key={route.runId} runId={route.runId} />;
  }
}

const once = () => null;

/** The claims desk, for the signed-in handler. */
function Desk() {
  const { data: me, problem } = usePolling(fetchMe, once);
  const route = useRoute();
  return (
    <>
      <Header route={route} me={me} />
      <main>
        {me ? (
          <MeContext value={me}>
            <Page route={route} />
          </MeContext>
        ) : (
          <LoadState what="your handler record" problem={problem} />
        )}
      </main>
    </>
  );
}

/** Every page needs a signed-in handler. */
export function App() {
  const signedIn = useSignedIn();
  if (signedIn === null)
    return (
      <main>
        <LoadState what="your sign-in" problem={null} />
      </main>
    );
  return signedIn ? <Desk /> : <SignInPage />;
}
