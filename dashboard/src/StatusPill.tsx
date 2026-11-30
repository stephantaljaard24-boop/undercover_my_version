import type { ReactNode } from "react";
import type { Tone } from "./labels";

/** A status, shown with a color and a word. */
export function StatusPill({
  tone,
  children,
}: Readonly<{ tone: Tone; children: ReactNode }>) {
  return <span className={`pill tone-${tone}`}>{children}</span>;
}
