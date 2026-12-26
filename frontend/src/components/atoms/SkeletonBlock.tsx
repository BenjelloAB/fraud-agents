export function SkeletonBlock({ height, width = "100%", lines = 1 }: { height: number | string; width?: number | string; lines?: number }) {
  return (
    <div aria-busy="true" aria-live="polite" className="flex flex-col gap-2">
      {Array.from({ length: lines }, (_, i) => <div key={i} className="skeleton" style={{ height, width }} />)}
    </div>
  );
}
