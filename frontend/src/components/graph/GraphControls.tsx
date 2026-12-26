type H = 1 | 2 | 3;
export function GraphControls({ hops, onHops, preset, onPreset, onZoom, onReset }: { hops: H; onHops: (h: H) => void; preset: string; onPreset: (p: string) => void; onZoom: (d: 1 | -1) => void; onReset: () => void }) {
  return <div className="flex flex-wrap items-center gap-2">
    <select aria-label="Preset" value={preset} onChange={(e) => onPreset(e.target.value)}><option value="case">From case</option><option value="ieee_ring">IEEE shared-device ring</option><option value="paysim_chain">PaySim mule chain</option></select>
    <label>Hops <select value={hops} onChange={(e) => onHops(Number(e.target.value) as H)}>{[1, 2, 3].map((h) => <option key={h}>{h}</option>)}</select></label>
    <button className="btn" aria-label="Zoom in" onClick={() => onZoom(1)}>+</button><button className="btn" aria-label="Zoom out" onClick={() => onZoom(-1)}>−</button><button className="btn" onClick={onReset}>Reset view</button>
  </div>;
}
