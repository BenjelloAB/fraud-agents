"use client";
import { Moon, Sun } from "lucide-react";
import { useEffect, useState } from "react";
import { S } from "@/lib/strings";
import { APPEARANCE_EVENT, getTheme, toggleTheme, type Theme } from "@/lib/theme";

export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>("dark");
  useEffect(() => {
    const sync = () => setTheme(getTheme());
    sync(); window.addEventListener(APPEARANCE_EVENT, sync);
    return () => window.removeEventListener(APPEARANCE_EVENT, sync);
  }, []);
  const label = theme === "dark" ? S.theme.toLight : S.theme.toDark;
  return (
    <button type="button" className="btn" aria-label={label} title={`${label} (Shift+T)`} onClick={toggleTheme}>
      {theme === "dark" ? <Sun size={16} aria-hidden /> : <Moon size={16} aria-hidden />}
    </button>
  );
}
