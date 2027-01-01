import type { Block } from "./api";
import { Numbers, share } from "./Figures";

type Of<Name extends Block["type"]> = Extract<Block, { type: Name }>;

/** A few wholes on one scale, each divided into its parts. A part keeps its color in every bar. Every amount
 * is under "The numbers", and a part under the pointer says its own. */
export function Bars({ block }: { block: Of<"bars"> }) {
  const parts = block.bars.flatMap((bar) => bar.parts);
  const drawn = parts.filter((part) => part.size > 0);
  const labels = [...new Set(parts.map((part) => part.label))]; // one that came to nothing keeps its color
  const left = new Set(parts.filter((part) => part.rest).map((part) => part.label));
  const colored = labels.filter((label) => !left.has(label));
  const named = labels.filter((label) => drawn.some((part) => part.label === label));
  const paint = (label: string) => (left.has(label) ? "var(--rest)" : `var(--hue-${colored.indexOf(label) % 8})`);
  const most = Math.max(0, ...block.bars.map((bar) => bar.parts.reduce((sum, part) => sum + part.size, 0)));
  return (
    <section className="divided wholes">
      <h3>{block.label}</h3>
      {block.bars.map((bar) => (
        <div key={bar.label}>
          <p className="line-head">
            <strong>{bar.label}</strong>
            <span>{bar.value}</span>
          </p>
          <div className="whole-bar" aria-hidden="true">
            {labels.map((label) => {
              const part = bar.parts.find((one) => one.label === label);
              return part && part.size > 0 ? (
                <i
                  key={label}
                  title={`${label}: ${part.value}`}
                  style={{ width: `${share(part.size, most)}%`, background: paint(label) }}
                />
              ) : null;
            })}
          </div>
        </div>
      ))}
      <ul className="key" aria-hidden="true">
        {named.map((label) => (
          <li key={label}>
            <i style={{ background: paint(label) }} />
            {label}
          </li>
        ))}
      </ul>
      {block.note && <p className="quiet">{block.note}</p>}
      <Numbers
        of={block.label}
        heads={["", ...block.bars.map((bar) => bar.label)]}
        rows={labels.map((label) => [
          label,
          ...block.bars.map((bar) => bar.parts.find((part) => part.label === label)?.value ?? ""),
        ])}
      />
    </section>
  );
}
