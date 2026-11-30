/** Light, dark or the same as the computer, which this browser remembers. */

export const APPEARANCES = ["light", "dark", "system"] as const;
export type Appearance = (typeof APPEARANCES)[number];

const KEY = "undercover.appearance";

export function rememberedAppearance(): Appearance {
  const kept = window.localStorage.getItem(KEY);
  return kept === "light" || kept === "dark" ? kept : "system";
}

/** Color the page. With "system" the computer's setting decides. */
export function showAppearance(choice = rememberedAppearance()): void {
  if (choice === "system") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = choice;
}

export function chooseAppearance(choice: Appearance): void {
  window.localStorage.setItem(KEY, choice);
  showAppearance(choice);
}
