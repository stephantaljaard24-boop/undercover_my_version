import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { showAppearance } from "./appearance";
import "./styles/colors.css";
import "./styles/layout.css";
import "./styles/tables.css";
import "./styles/controls.css";

const root = document.getElementById("root");
if (!root) throw new Error("index.html has no #root element");

showAppearance();

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
