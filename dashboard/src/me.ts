import { createContext, useContext } from "react";
import type { Handler } from "./api";

export const MeContext = createContext<Handler | null>(null);

/** The signed-in handler, on any page behind the sign-in. */
export function useMe(): Handler {
  const me = useContext(MeContext);
  if (!me) throw new Error("No handler is signed in");
  return me;
}
