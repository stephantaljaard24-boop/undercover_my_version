import type { ReactNode } from "react";

/** The top of every page: its title and what the page is for. */
export function PageHeader({
  title,
  purpose,
}: Readonly<{ title: ReactNode; purpose: ReactNode }>) {
  return (
    <div className="page-header">
      <h1>{title}</h1>
      <p className="muted">{purpose}</p>
    </div>
  );
}
