import { Bar, BarChart, ErrorBar, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis, Cell } from "recharts";
import { ChartFrame } from "@/components/charts";
import { Table, Tags, type J } from "./parts";
const V = [["a_tabular_baseline", "Tabular"], ["b_plus_behavioral", "+ Behavioral"], ["c_plus_graph", "+ Graph"], ["d_plus_behavioral_plus_graph", "+ Both"]];
const K = ["pr_auc", "recall_at_90_precision", "recall_at_1pct_fpr", "fpr_legit", "expected_cost", "brier", "new_entities_pr_auc", "known_entities_pr_auc", "delta_pr_auc", "delta_expected_cost", "ci_overlap_with_baseline"];
export function A1Chart({ variants, tag }: { variants: J; tag: string }) {
  const data = V.map(([id, name]) => { const v = variants[id] ?? {}; return { ...v, name, err: v.pr_auc_ci95 && [v.pr_auc - v.pr_auc_ci95[0], v.pr_auc_ci95[1] - v.pr_auc] }; });
  const table = <Table cols={["Variant", ...K, "95% CI", "flags"]} rows={data.map((d) => [d.name, ...K.map((k) => d[k]), d.pr_auc_ci95, d.flags?.length ? <span className="text-block">{d.flags.join("; ")}</span> : null])} />;
  return <section><h3>{tag} <Tags name={tag} /></h3>
    <ChartFrame title={`PR-AUC by signal set, ${tag}`} reading="Compare each interval with the baseline." ariaLabel={data.map((d) => `${d.name} ${d.pr_auc}`).join(", ")} table={table}>
      <ResponsiveContainer width="100%" height={300}><BarChart data={data} accessibilityLayer>
        <XAxis dataKey="name" /><YAxis domain={[0, 1]} /><Tooltip />
        {data[0].pr_auc != null && <ReferenceLine y={data[0].pr_auc} stroke="rgb(var(--s8))" strokeDasharray="4 4" label="Baseline" />}
        <Bar dataKey="pr_auc">{data.map((d, i) => <Cell key={d.name} fill={`rgb(var(--s${i + 1}))`} />)}<ErrorBar dataKey="err" width={8} stroke="rgb(var(--text-secondary))" /></Bar>
      </BarChart></ResponsiveContainer>
    </ChartFrame>{table}</section>;
}
