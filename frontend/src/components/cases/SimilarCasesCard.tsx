import { ActionChip, Gauge, UntrustedText } from "@/components/atoms";
import type { SimilarCasesCard as Data } from "@/types/contracts";
import { Card } from "./parts";
const LABEL = { fraud: "text-block", legit: "text-approve", unknown: "text-degraded" };
export function SimilarCasesCard({ card, onOpenCase }: { card: Data | null; onOpenCase: (id: string) => void }) {
  return <Card title="Similar cases" className="lg:col-span-5">{!card?.items.length ? <p>No similar labelled cases yet. This is normal early in a stream.</p> : <>
    <p className="text-text-muted">{card.retriever}, as of {card.as_of_time}. Only cases labelled by then are shown.</p>
    {card.items.map((i) => <div key={i.case_id} className="space-y-1 border-t pt-2"><p className="flex flex-wrap gap-2"><button type="button" className="font-mono underline" onClick={() => onOpenCase(i.case_id)}>{i.case_id}</button><span className={LABEL[i.label]}>{i.label}</span><ActionChip action={i.action} /><span>{i.time_bucket}</span></p>
      <Gauge value={i.similarity} label="similarity" /><p className="font-mono">{i.matched_fields.join(", ")}</p>{i.quoted_analyst_note && <blockquote className="border-l-4 pl-2"><UntrustedText text={i.quoted_analyst_note} /></blockquote>}</div>)}
  </>}</Card>;
}
