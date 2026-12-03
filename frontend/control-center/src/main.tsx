import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./OperatorWorkspace";
import RuntimeErrorBoundary from "./RuntimeErrorBoundary";
import "./styles.css";
import "./compact-control-center.css";
import "./demo-operator-focus.css";
import "./product-finish-ux.css";


const root = document.getElementById("root");
if (!root) {
  throw new Error("Missing #root element");
}

createRoot(root).render(
  <StrictMode>
    <RuntimeErrorBoundary>
      <App />
    </RuntimeErrorBoundary>
  </StrictMode>
);
