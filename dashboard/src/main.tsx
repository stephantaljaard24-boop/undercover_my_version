import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { showAppearance } from "./appearance";
import "./styles/layout.css";
import "./styles/tables.css";
import "./styles/controls.css";
// Last, so that a status color also colors a panel.
import "./styles/colors.css";

const root = document.getElementById("root");
if (!root) throw new Error("index.html has no #root element");

showAppearance();

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
