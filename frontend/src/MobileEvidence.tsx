import { type ReactNode, useEffect, useState } from "react";
import { Overlay } from "./ExtensionUi";

export default function MobileEvidence({ open, close, children }: { open: boolean; close: () => void; children: ReactNode }) {
  const [mobile, setMobile] = useState(() => matchMedia("(width < 780px)").matches);
  useEffect(() => {
    const media = matchMedia("(width < 780px)");
    const change = () => setMobile(media.matches);
    media.addEventListener("change", change);
    return () => media.removeEventListener("change", change);
  }, []);
  return mobile && open ? <Overlay title="Visualizador de fonte" close={close} className="mobile-evidence">{children}</Overlay> : <>{children}</>;
}

export function useMobileKeyboard() {
  useEffect(() => {
    const viewport = window.visualViewport;
    if (!viewport) return;
    const root = document.documentElement;
    let baseline = window.innerHeight;
    const update = () => {
      const focused = document.activeElement?.matches(".chat-input input");
      if (!focused) baseline = window.innerHeight;
      const inset = Math.max(0, window.innerHeight - viewport.height - viewport.offsetTop);
      if (focused && viewport.scale === 1 && baseline - viewport.height > 100) {
        root.dataset.keyboard = "open";
        root.style.setProperty("--keyboard-inset", `${inset}px`);
      } else {
        delete root.dataset.keyboard;
        root.style.removeProperty("--keyboard-inset");
      }
    };
    viewport.addEventListener("resize", update);
    viewport.addEventListener("scroll", update);
    document.addEventListener("focusin", update);
    return () => {
      viewport.removeEventListener("resize", update);
      viewport.removeEventListener("scroll", update);
      document.removeEventListener("focusin", update);
      delete root.dataset.keyboard;
      root.style.removeProperty("--keyboard-inset");
    };
  }, []);
}
