import { NODE_TYPE_LABELS, NODE_TYPES, type NodeType } from "../../types/graph";
import { cn } from "../../utils/cn";
import { NODE_ICONS } from "./GraphNode";

interface GraphControlsProps {
  hidden: Set<NodeType>;
  counts: Record<NodeType, number>;
  onChange: (hidden: Set<NodeType>) => void;
}

/** Node-type toggles. Pressed = shown. "All" shows every type again. */
export default function GraphControls({ hidden, counts, onChange }: GraphControlsProps) {
  function toggle(type: NodeType) {
    const next = new Set(hidden);
    if (next.has(type)) next.delete(type);
    else next.add(type);
    onChange(next);
  }
  const chip = "inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs font-medium transition-colors";
  return (
    <div role="group" aria-label="Graph node types" className="flex flex-wrap gap-1.5">
      <button
        type="button"
        aria-pressed={hidden.size === 0}
        onClick={() => onChange(new Set())}
        className={cn(chip, hidden.size === 0 ? "border-zinc-500 bg-surface-strong text-zinc-100" : "border-line text-zinc-400 hover:text-zinc-200")}
      >
        All
      </button>
      {NODE_TYPES.filter((type) => counts[type] > 0).map((type) => {
        const Icon = NODE_ICONS[type];
        const shown = !hidden.has(type);
        return (
          <button
            key={type}
            type="button"
            aria-pressed={shown}
            onClick={() => toggle(type)}
            className={cn(chip, shown ? "border-zinc-500 bg-surface-strong text-zinc-100" : "border-line text-zinc-500 line-through hover:text-zinc-300")}
          >
            <Icon className="size-3.5" aria-hidden />
            {NODE_TYPE_LABELS[type]} ({counts[type]})
          </button>
        );
      })}
    </div>
  );
}
