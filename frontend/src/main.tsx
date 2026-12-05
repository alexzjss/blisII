import React from "react";
import ReactDOM from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import "@fontsource-variable/sora";
import "@fontsource/atkinson-hyperlegible/latin-400.css";
import "@fontsource/atkinson-hyperlegible/latin-700.css";
import "./styles.css";
import "./extensions.css";
import "./redesign.css";
import "./mobile.css";
import "./a11y.css";
import tokens from "./design-tokens.json";

const palette = (colors: Record<string, string>) => Object.entries(colors)
  .map(([name, value]) => `--${name.replace(/[A-Z]/g, (letter) => `-${letter.toLowerCase()}`)}:${value};`).join("");
const themeTokens = document.createElement("style");
themeTokens.textContent = `:root{${palette(tokens.light)}${Object.entries(tokens.radius).map(([name, value]) => `--radius-${name}:${value}px;`).join("")}
  --sidebar-width:${tokens.layout.sidebar}px;--canvas-inset:${tokens.layout.canvasInset}px;--content-max:${tokens.layout.contentMax}px;--shadow:${tokens.shadow};}
  :root[data-theme="dark"]{${palette(tokens.dark)}}`;
document.head.appendChild(themeTokens);
try {
  document.documentElement.dataset.theme = localStorage.getItem("klauz-theme") === "dark" ? "dark" : "light";
} catch {
  document.documentElement.dataset.theme = "light";
}

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, staleTime: 5_000 } },
});

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>,
);
