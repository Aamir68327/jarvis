import React from "react";
import ReactDOM from "react-dom/client";
import Index from "./routes/index";
import "./styles.css";

const root = document.getElementById("root");
if (root) {
  ReactDOM.createRoot(root).render(
    <React.StrictMode>
      <Index />
    </React.StrictMode>
  );
}
