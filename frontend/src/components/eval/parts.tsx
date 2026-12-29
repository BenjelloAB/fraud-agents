/* eslint-disable @typescript-eslint/no-explicit-any */
import { ProvenanceBadge } from "@/components/atoms";
import { DASH } from "@/lib/format";
export type J = any;
export const show = (v: J): string => v === null || v === undefined ? DASH : typeof v === "number" ? String(Number(v.toFixed(4))) : typeof v === "object" ? JSON.stringify(v) : String(v);
export const Tags = ({ name }: { name: string }) => <>
  {name.includes("paysim") && <ProvenanceBadge kind="SYNTHETIC" />}
  {name.includes("with_balances") && <ProvenanceBadge kind="LEAK" title="balance columns reveal the label" />}
</>;
export function Table({ cols, rows }: { cols: string[]; rows: J[][] }) {
return (
<div className="overflow-x-auto rounded-md border border-slate-800">
  <table className="min-w-full border-collapse text-left text-sm tabular-nums">
    <thead>
      <tr className="border-b border-slate-700 bg-slate-900/60">
        {cols.map((c) => (
          <th key={c} className="whitespace-nowrap px-4 py-2.5 font-medium text-slate-300">
            {c}
          </th>
        ))}
      </tr>
    </thead>
    <tbody className="divide-y divide-slate-800/70">
      {rows.map((r, i) => (
        <tr key={i} className="hover:bg-slate-800/40">
          {r.map((v, j) => (
            <td key={j} className="whitespace-nowrap px-4 py-2 text-slate-100">
              {typeof v === "object" && v?.$$typeof ? v : show(v)}
            </td>
          ))}
        </tr>
      ))}
    </tbody>
  </table>
</div>
);
}
const flat = (v: J, path: string): [string, J][] => v && typeof v === "object" && !Array.isArray(v)
  ? Object.entries(v).flatMap(([k, x]) => flat(x, path ? `${path}.${k}` : k)) : [[path, v]];
export const Fields = ({ data }: { data: J }) => <Table cols={["Field", "Value", ""]} rows={flat(data, "").map(([k, v]) => [k, v, <Tags key={k} name={k} />])} />;
