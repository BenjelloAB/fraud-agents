"use client";
import { MonitorPlay } from "lucide-react";
import { useEffect, useState } from "react";
import { S } from "@/lib/strings";
import { APPEARANCE_EVENT, getDensity, toggleDensity } from "@/lib/theme";

export function DensityToggle() {
  const [on, setOn] = useState(false);
  useEffect(() => {
    const sync = () => setOn(getDensity() === "projector");
    sync(); window.addEventListener(APPEARANCE_EVENT, sync);
    return () => window.removeEventListener(APPEARANCE_EVENT, sync);
  }, []);
  return (
    <button type="button" className={`btn ${on ? "bg-hover" : ""}`} aria-pressed={on} title={`${S.theme.projector} (P)`} onClick={toggleDensity}>
      <MonitorPlay size={16} aria-hidden /><span className="hidden 2xl:inline">{S.theme.projector}</span>
      <span className="sr-only 2xl:hidden">{S.theme.projector}</span>
    </button>
  );
}
