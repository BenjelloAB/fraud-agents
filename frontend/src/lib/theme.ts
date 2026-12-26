export type Theme = "dark" | "light";
export type Density = "laptop" | "projector";
export const THEME_KEY = "fa.theme";
export const DENSITY_KEY = "fa.density";
export const APPEARANCE_EVENT = "fa:appearance";

const save = (k: string, v: string) => { try { sessionStorage.setItem(k, v); } catch { /* storage blocked */ } };
export const getTheme = (): Theme => (document.documentElement.classList.contains("dark") ? "dark" : "light");
export const getDensity = (): Density => (document.documentElement.dataset.density === "projector" ? "projector" : "laptop");
export function setTheme(t: Theme) {
  document.documentElement.classList.toggle("dark", t === "dark");
  save(THEME_KEY, t); window.dispatchEvent(new Event(APPEARANCE_EVENT));
}
export function setDensity(d: Density) {
  if (d === "projector") document.documentElement.dataset.density = d;
  else delete document.documentElement.dataset.density;
  save(DENSITY_KEY, d); window.dispatchEvent(new Event(APPEARANCE_EVENT));
}
export const toggleTheme = () => setTheme(getTheme() === "dark" ? "light" : "dark");
export const toggleDensity = () => setDensity(getDensity() === "projector" ? "laptop" : "projector");

/** Runs before paint. prefers-color-scheme counts only when nothing is stored; unknown means dark. */
export const NO_FLASH_SCRIPT = `try{var t=sessionStorage.getItem("${THEME_KEY}");if(!t)t=matchMedia("(prefers-color-scheme: light)").matches?"light":"dark";document.documentElement.classList.toggle("dark",t==="dark");if(sessionStorage.getItem("${DENSITY_KEY}")==="projector")document.documentElement.dataset.density="projector"}catch(e){}`;
