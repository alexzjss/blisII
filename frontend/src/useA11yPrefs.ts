import { useState } from "react";

const storageKey = "klauz-a11y";
const defaults = {
  font: "100", contrast: "off", spacing: "off", dyslexia: "off",
  motion: "system", links: "off", focus: "off", status: "off",
} as const;
export type A11yPrefs = Record<keyof typeof defaults, string>;

function applyPrefs(prefs: A11yPrefs) {
  for (const [key, value] of Object.entries(prefs)) {
    document.documentElement.setAttribute(`data-a11y-${key}`, value);
  }
}

export function useA11yPrefs() {
  const [prefs, setPrefs] = useState<A11yPrefs>(() => {
    const initial = { ...defaults } as A11yPrefs;
    for (const key of Object.keys(defaults) as (keyof A11yPrefs)[]) {
      initial[key] = document.documentElement.getAttribute(`data-a11y-${key}`) ?? defaults[key];
    }
    return initial;
  });
  function save(next: A11yPrefs) {
    applyPrefs(next);
    setPrefs(next);
    try { localStorage.setItem(storageKey, JSON.stringify(next)); } catch { /* optional storage */ }
  }
  return { prefs, change: (key: keyof A11yPrefs, value: string) => save({ ...prefs, [key]: value }), reset: () => save({ ...defaults }) };
}
