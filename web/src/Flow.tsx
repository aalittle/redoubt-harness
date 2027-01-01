import type { Block } from "./api";
import { ACROSS, drawing, POST, type Colour } from "./bands";
import { Numbers } from "./Figures";

type Of<Name extends Block["type"]> = Extract<Block, { type: Name }>;

const paint = (colour: Colour | "whole") =>
  colour === "whole" ? "var(--ink)" : colour === "rest" ? "var(--rest)" : `var(--hue-${colour % 8})`;

/** One amount dividing into parts. There are two drawings, and the styles show the one that fits: a narrow
 * place has no room for what the parts are made of. All of it is under "The numbers", in words. */
export function Flow({ block }: { block: Of<"flow"> }) {
  return (
    <section className="divided">
      <h3>{block.label}</h3>
      <p>
        {block.whole}: <strong>{block.value}</strong>
      </p>
      {block.size > 0 && [true, false].map((deep) => {
        const drawn = drawing(block.branches, block.size, deep);
        return (
          <div key={`${deep}`} className={deep ? "flow deep" : "flow"} style={{ height: drawn.height }} aria-hidden="true">
            <svg viewBox={`0 0 ${ACROSS} ${drawn.height}`} preserveAspectRatio="none">
              {drawn.bands.map((band, at) => (
                <path key={at} d={band.d} fill={paint(band.colour)} />
              ))}
              {drawn.posts.map((post, at) => (
                <rect
                  key={at}
                  x={post.left}
                  y={post.top}
                  width={POST}
                  height={Math.max(1.5, post.height)}
                  fill={paint(post.colour)}
                />
              ))}
            </svg>
            {drawn.tags.map((tag, at) => (
              <span key={at} className="tag" style={{ top: tag.top }}>
                <strong>{tag.label}</strong>
                <span>{tag.value}</span>
              </span>
            ))}
            {drawn.ends.map((tag, at) => (
              <span key={at} className="end-tag" style={{ top: tag.top }}>
                <span>{tag.label}</span>
                <span>{tag.value}</span>
              </span>
            ))}
          </div>
        );
      })}
      {block.note && <p className="quiet">{block.note}</p>}
      <Numbers
        of={block.label}
        rows={block.branches.flatMap((branch) => [
          [branch.label, branch.value],
          ...branch.parts.map((part) => [`${branch.label}, ${part.label}`, part.value]),
        ])}
      />
    </section>
  );
}
