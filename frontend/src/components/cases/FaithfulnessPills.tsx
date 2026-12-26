import type { Faithfulness } from "@/types/contracts";
const TIP = { R1: "Every number in the text appears in the evidence", R2: "Action is inside the guard band", R3: "Names at least 2 of the top 3 drivers", R4: "Cites only valid evidence fields", R5: "States when graph evidence is missing or the run is degraded" };
export function FaithfulnessPills({ f }: { f: Faithfulness }) {
  return <div><p className="flex flex-wrap items-center gap-2">{(["R1", "R2", "R3", "R4", "R5"] as const).map((k) => <span key={k} title={TIP[k]} className={`rounded-full border px-2 ${f[k] ? "bg-approve-tint text-approve" : "bg-block-tint text-block"}`}>{k} {f[k] ? "✓" : "✕"}</span>)}<span>{f.score} faithfulness score (not correctness)</span></p>
    {f.failures.length > 0 && <details><summary>Why it failed</summary><ul>{f.failures.map((x) => <li key={x}>{x}</li>)}</ul></details>}</div>;
}
