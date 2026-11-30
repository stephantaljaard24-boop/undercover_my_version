import { useEffect, useId, useRef } from "react";
import type { ReactNode } from "react";

/**
 * The dashboard's own dialog, which asks before an action that changes the agent
 * or a setting. `ready` is false while the dialog still needs something typed.
 */
export function ConfirmDialog({
  title,
  action,
  busy,
  problem,
  ready = true,
  danger = false,
  onConfirm,
  onCancel,
  children,
}: Readonly<{
  title: string;
  action: string;
  busy: boolean;
  problem: string | null;
  ready?: boolean;
  /** Whether the action turns something down or ends it. */
  danger?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
  children: ReactNode;
}>) {
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useId();

  useEffect(() => {
    const shown = dialog.current;
    shown?.showModal();
    return () => {
      shown?.close();
    };
  }, []);

  return (
    <dialog
      ref={dialog}
      className="panel confirm"
      aria-labelledby={heading}
      onCancel={(event) => {
        // Escape: the page decides when the dialog goes.
        event.preventDefault();
        onCancel();
      }}
    >
      <h2 id={heading}>{title}</h2>
      {children}
      {problem && (
        <p className="error" role="alert">
          {problem}
        </p>
      )}
      <div className="actions">
        <button type="button" className="button quiet" onClick={onCancel}>
          Cancel
        </button>
        <button
          type="button"
          className={danger ? "button alert" : "button"}
          disabled={busy || !ready}
          onClick={onConfirm}
        >
          {action}
        </button>
      </div>
    </dialog>
  );
}
