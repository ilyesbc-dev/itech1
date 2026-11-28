import React from "react";
import ReactDOM from "react-dom/client";
// fonts are bundled locally (offline): Inter for Latin scripts, Cairo for Arabic
import "@fontsource/inter/400.css";
import "@fontsource/inter/500.css";
import "@fontsource/inter/600.css";
import "@fontsource/inter/700.css";
import "@fontsource/cairo/400.css";
import "@fontsource/cairo/600.css";
import "@fontsource/cairo/700.css";
import "./i18n";
import "./index.css";
import App from "./App";

ReactDOM.createRoot(document.getElementById("root")!).render(<React.StrictMode><App /></React.StrictMode>);
