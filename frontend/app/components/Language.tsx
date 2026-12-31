"use client";

import {createContext, useContext, useEffect, useState, type ReactNode} from "react";

const storageKey = "mto-language";
type LanguageValue = {
  fil: boolean;
  t: (english: string, filipino: string) => string;
  toggle: () => void;
};
const Language = createContext<LanguageValue>({fil:false, t: english => english, toggle: () => {}});

export const useLanguage = () => useContext(Language);

export function LanguageProvider({children}: {children: ReactNode}) {
  const [fil, setFil] = useState(false);
  useEffect(() => {
    try { setFil(localStorage.getItem(storageKey) === "fil"); } catch { /* Private browsing */ }
  }, []);
  useEffect(() => { document.documentElement.lang = fil ? "fil" : "en"; }, [fil]);

  function toggle() {
    try { localStorage.setItem(storageKey, fil ? "en" : "fil"); } catch { /* In-memory fallback */ }
    setFil(!fil);
  }

  return <Language.Provider value={{fil, toggle, t: (english, filipino) => fil ? filipino : english}}>
    <a href="#main-content" className="skip-link">{fil ? "Pumunta sa pangunahing nilalaman" : "Skip to main content"}</a>
    {children}
  </Language.Provider>;
}
