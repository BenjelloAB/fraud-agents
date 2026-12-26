import { Bar, BarChart, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChartFrame } from "@/components/charts";
import { Table, type J } from "./parts";
export function Bars({ title, data, series }: { title: string; data: J[]; series: [string, number][] }) {
  return <ChartFrame title={title} reading="Exact values are in the table view." ariaLabel={`${title}. ${JSON.stringify(data)}`}
    table={<Table cols={["", ...series.map(([k]) => k)]} rows={data.map((d) => [d.name, ...series.map(([k]) => d[k])])} />}>
    <ResponsiveContainer width="100%" height={260}><BarChart data={data} accessibilityLayer>
      <XAxis dataKey="name" /><YAxis /><Tooltip /><Legend />
      {series.map(([k, c]) => <Bar key={k} dataKey={k} fill={`rgb(var(--s${c}))`} />)}
    </BarChart></ResponsiveContainer>
  </ChartFrame>;
}
