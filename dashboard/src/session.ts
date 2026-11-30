/** Signing a handler in and out with Supabase Auth. Nothing else knows Supabase. */
import { createClient } from "@supabase/supabase-js";
import type { SupabaseClient } from "@supabase/supabase-js";
import { useEffect, useState } from "react";

let client: SupabaseClient | undefined;

function auth(): SupabaseClient["auth"] {
  // The hash is the dashboard's page address, so Supabase leaves it alone.
  client ??= createClient(
    import.meta.env.VITE_SUPABASE_URL,
    import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY,
    { auth: { detectSessionInUrl: false } },
  );
  return client.auth;
}

/** Whether a handler is signed in, or null until that is known. */
export function useSignedIn(): boolean | null {
  const [signedIn, setSignedIn] = useState<boolean | null>(null);
  useEffect(() => {
    const { data } = auth().onAuthStateChange((_event, session) => {
      setSignedIn(session !== null);
    });
    return () => {
      data.subscription.unsubscribe();
    };
  }, []);
  return signedIn;
}

export async function signIn(email: string, password: string): Promise<void> {
  const { error } = await auth().signInWithPassword({ email, password });
  if (error?.code === "invalid_credentials")
    throw new Error("The email or password is wrong.");
  if (error) throw new Error(error.message);
}

/** Sign out of this browser, leaving the handler's other sessions alone. */
export async function signOut(): Promise<void> {
  const { error } = await auth().signOut({ scope: "local" });
  if (error) throw new Error(error.message);
}

/** The signed-in handler's access token, refreshed if it has run out. */
export async function accessToken(): Promise<string | null> {
  const { data } = await auth().getSession();
  return data.session?.access_token ?? null;
}
