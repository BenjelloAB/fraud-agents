import type { GraphEdge, GraphNode } from "./GraphCanvas";
const n = (id: string, type: GraphNode["type"], x: number, y: number, fraud = 0): GraphNode => ({ id, label: id, type, x, y, hop: 1, is_known_fraud: !!fraud });
const e = (source: string, target: string, type: GraphEdge["type"], step?: number, amount?: number): GraphEdge => ({ source, target, type, step, amount });
export const PRESETS = {
  ieee_ring: { pattern: "shared_device_ring" as const, focus: "E3",
    nodes: [n("D1", "device", 380, 210), n("E1", "entity", 380, 100), n("E2", "entity", 485, 176, 1), n("E3", "entity", 445, 299), n("E4", "entity", 315, 299, 1), n("E5", "entity", 275, 176), n("M1", "email", 380, 36), n("M2", "email", 600, 120), n("A1", "address", 150, 250), n("T3", "transaction", 462, 338), n("T4", "transaction", 298, 338, 1)],
    edges: [...[1, 2, 3, 4, 5].map((i) => e(`E${i}`, "D1", "USED_DEVICE")), e("E1", "M1", "USES_EMAIL"), e("E2", "M2", "USES_EMAIL"), e("E5", "A1", "LOCATED_AT"), e("E3", "T3", "PAID_WITH"), e("E4", "T4", "PAID_WITH"), e("E2", "E4", "SHARED_ENTITY"), e("E3", "E2", "SHARED_ENTITY")] },
  paysim_chain: { pattern: "mule_chain" as const, focus: "U1",
    nodes: [n("V1", "entity", 70, 110, 1), n("V2", "entity", 70, 210, 1), n("V3", "entity", 70, 310), n("U1", "entity", 300, 160), n("U2", "entity", 300, 280), n("S1", "mule_sink", 560, 210, 1), n("C1", "entity", 700, 210)],
    edges: [e("V1", "U1", "TRANSFER", 412, 9500), e("V2", "U1", "TRANSFER", 413, 6200), e("V3", "U2", "TRANSFER", 413, 7800), e("U1", "S1", "CASH_OUT", 414, 14800), e("U2", "S1", "CASH_OUT", 416, 7100), e("S1", "C1", "CASH_OUT", 417, 21400)] },
};
