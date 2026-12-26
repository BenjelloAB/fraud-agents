import { Table, Tags, type J } from "./parts";
export function SegmentDots({ data }: { data: J }) {
  return <>{Object.entries<J>(data).filter(([, v]) => v?.segments).map(([tag, t]) => <section key={tag}><h3>{tag} <Tags name={tag} /></h3>
    <Table cols={["Segment", "n", "alert_rate", "fpr_legit", "FPR ratio (line = 1)"]} rows={Object.entries<J>(t.segments).flatMap(([s, g]) => Object.entries<J>(g.values).map(([v, x]) =>
      [`${s}: ${v}`, x.n, x.alert_rate, x.fpr_legit, typeof x.fpr_ratio_vs_overall !== "number" ? x.status : <svg key={v} width="200" height="16" role="img" aria-label={`ratio ${x.fpr_ratio_vs_overall}`}>
        <line x1="50" x2="50" y1="0" y2="16" stroke="rgb(var(--s8))" /><circle cx={Math.min(190, x.fpr_ratio_vs_overall * 50)} cy="8" r={Math.min(7, 2 + Math.sqrt(x.n) / 5)} fill="rgb(var(--s1))" /><title>{x.fpr_ratio_vs_overall}</title></svg>]))} />
  </section>)}<p>{data.note ?? "Non-protected operational segments only; neither dataset has demographic attributes."}</p></>;
}
