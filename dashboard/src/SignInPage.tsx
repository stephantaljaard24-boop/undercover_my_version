import { useState } from "react";
import type { SyntheticEvent } from "react";
import { signIn } from "./session";
import { useAction } from "./useAction";

/** Where a handler signs in. There is no sign-up. */
export function SignInPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const { busy, problem, run } = useAction();

  function submit(event: SyntheticEvent) {
    event.preventDefault();
    run(() => signIn(email, password));
  }

  return (
    <main className="sign-in">
      <form className="panel card" aria-label="Sign in" onSubmit={submit}>
        <p className="brand">UnderCover</p>
        <p className="tagline">The claims desk</p>
        <h1>Sign in</h1>
        <p className="muted">
          For UnderCover&apos;s claims handlers, with your work email.
        </p>
        <label className="stacked">
          Email
          <input
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(event) => {
              setEmail(event.target.value);
            }}
          />
        </label>
        <label className="stacked">
          Password
          <input
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => {
              setPassword(event.target.value);
            }}
          />
        </label>
        <button className="button" type="submit" disabled={busy}>
          Sign in
        </button>
        {problem && (
          <p className="error" role="alert">
            {problem}
          </p>
        )}
      </form>
    </main>
  );
}
