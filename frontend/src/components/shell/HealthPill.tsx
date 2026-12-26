import { CircleCheck, CircleX, Database, DatabaseZap, TriangleAlert } from "lucide-react";
import { Chip } from "@/components/atoms/ActionChip";
import { S } from "@/lib/strings";

const OK = "text-approve bg-approve-tint border-approve/40";
const WARN = "text-degraded bg-degraded-tint border-degraded/40";
const BAD = "text-block bg-block-tint border-block/40";

/* The API reports "degraded" whenever Neo4j is offline; that is already shown by the Neo4j pill. */
export function HealthPill({ api, neo4j }: { api: "ok" | "degraded" | "down"; neo4j?: "connected" | "degraded" | "offline" }) {
  return (
    <span className="flex gap-2">
      {api === "down" ? <Chip icon={CircleX} cls={BAD} shape="rounded-full">{S.health.apiDown}</Chip>
        : api === "degraded" && neo4j === "connected" ? <Chip icon={TriangleAlert} cls={WARN} shape="rounded-full">{S.health.apiDegraded}</Chip>
        : <Chip icon={CircleCheck} cls={OK} shape="rounded-full">{S.health.apiOk}</Chip>}
      {neo4j && (neo4j === "connected" ? <Chip icon={Database} cls={OK} shape="rounded-full">{S.health.neoConnected}</Chip> : (
        <span tabIndex={0} title={S.health.neoHint} aria-label={`${neo4j === "offline" ? S.health.neoOffline : S.health.neoDegraded}. ${S.health.neoHint}`}>
          <Chip icon={DatabaseZap} cls={WARN} shape="rounded-full">{neo4j === "offline" ? S.health.neoOffline : S.health.neoDegraded}</Chip>
        </span>))}
    </span>
  );
}
