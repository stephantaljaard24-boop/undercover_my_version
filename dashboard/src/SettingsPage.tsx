import { useState } from "react";
import {
  APPEARANCES,
  chooseAppearance,
  rememberedAppearance,
} from "./appearance";
import type { Appearance } from "./appearance";
import { formatDateTime } from "./labels";
import { LoadState } from "./LoadState";
import { PageHeader } from "./PageHeader";
import { changesBetween } from "./settingFields";
import { fetchSettings } from "./settings";
import type { AllowedModel, SettingsChange } from "./settings";
import { SettingsForm } from "./SettingsForm";
import { usePolling } from "./usePolling";

const APPEARANCE_LABELS: Record<Appearance, string> = {
  light: "Light",
  dark: "Dark",
  system: "Same as the computer",
};

function AppearanceChoice() {
  const [chosen, setChosen] = useState(rememberedAppearance);
  return (
    <fieldset className="panel card choices">
      <legend>Appearance</legend>
      <p className="muted small">Remembered by this browser.</p>
      {APPEARANCES.map((appearance) => (
        <label key={appearance} className="field">
          <input
            type="radio"
            name="appearance"
            checked={chosen === appearance}
            onChange={() => {
              chooseAppearance(appearance);
              setChosen(appearance);
            }}
          />
          {APPEARANCE_LABELS[appearance]}
        </label>
      ))}
    </fieldset>
  );
}

/** A price to at least three decimals, so that the prices line up. */
function price(dollars: string): string {
  const [whole = "", fraction = ""] = dollars.split(".");
  return `$${whole}.${fraction.padEnd(3, "0")}`;
}

function Models({ models }: Readonly<{ models: AllowedModel[] }>) {
  return (
    <section className="panel card">
      <h2>Models the claim agent may use</h2>
      <p className="muted small">
        The platform team sets these in data/models.json. Prices are in dollars
        for a million tokens.
      </p>
      <table className="grid" aria-label="Models allowed">
        <thead>
          <tr>
            <th>Model</th>
            <th>Reasoning efforts</th>
            <th className="amount">Price in</th>
            <th className="amount">Price out</th>
          </tr>
        </thead>
        <tbody>
          {models.map((model) => (
            <tr key={model.model}>
              <td className="mono">{model.model}</td>
              <td>{model.efforts.join(", ")}</td>
              <td className="amount mono">{price(model.input_price)}</td>
              <td className="amount mono">{price(model.output_price)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

/** Every change, newest first, with what it changed from the one before. */
function History({ history }: Readonly<{ history: SettingsChange[] }>) {
  return (
    <section className="panel card">
      <h2>Changes</h2>
      <table className="grid" aria-label="Changes to the settings">
        <thead>
          <tr>
            <th>When</th>
            <th>Who</th>
            <th>What changed</th>
          </tr>
        </thead>
        <tbody>
          {history.map((change, index) => {
            const before = history.at(index + 1);
            return (
              <tr key={change.changed_at}>
                <td className="nowrap">{formatDateTime(change.changed_at)}</td>
                <td className="nowrap">{change.changed_by ?? "Setup"}</td>
                <td>
                  {before
                    ? changesBetween(before.settings, change.settings).join(
                        "; ",
                      )
                    : "The starting settings"}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}

const once = () => null;

export function SettingsPage() {
  const { data, problem, reload } = usePolling(fetchSettings, once);
  return (
    <>
      <PageHeader
        title="Settings"
        purpose="The limits the platform works to, who changed them, and how this dashboard looks."
      />
      {data ? (
        <>
          {/* A saved change starts the form again from what was saved. */}
          <SettingsForm
            key={data.history.length}
            settings={data.settings}
            onSaved={reload}
          />
          <History history={data.history} />
          <Models models={data.models} />
        </>
      ) : (
        <LoadState what="the settings" problem={problem} />
      )}
      <AppearanceChoice />
    </>
  );
}
