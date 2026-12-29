import type { Pack, ScreenShown } from "./api";
import { Looks, Unfolding } from "./Figures";
import { CantTell } from "./messages";
import type { Target } from "./Ask";

/** What code found that is worth a second look. Each one counts as something that needs a person. */
export function Checks({
  name,
  pack,
  shown,
  asked,
  onReview,
  onSteps,
}: {
  name: string; // the screen it is from
  pack: Pack;
  shown: ScreenShown;
  asked: ReadonlySet<string>;
  onReview: () => void;
  onSteps: (open: Target) => void;
}) {
  return (
    <Unfolding pick={null} shown={shown} around={{ name, pack, owner: true, asked, onReview, onSteps }}>
      {(shown.view?.blocks ?? []).map((block, index) =>
        block.type === "figure" ? (
          <section key={index} className="band">
            <CantTell>
              <p>
                {block.label}: {block.value}. {block.note}
              </p>
            </CantTell>
          </section>
        ) : block.type === "notices" ? (
          <div key={index} className="band">
            <Looks block={block} owner asked={asked} onReview={onReview} />
          </div>
        ) : null,
      )}
    </Unfolding>
  );
}
