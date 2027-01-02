import type { Way } from "./api";
import { pressed, useAsk } from "./AtOnce";
import { Message } from "./messages";
import { Button } from "./parts";
import { useAction, useMeant } from "./shared";

/** The buttons that settle what a paragraph says. Only an owner is shown them. */
export function Ways({
  ways,
  asked,
  onReview,
}: {
  ways: Way[];
  asked: ReadonlySet<string>; // changes that now wait in Review
  onReview: () => void;
}) {
  const ask = useAsk();
  const { busy, note, act } = useAction();
  // Once one is saved, the next question's buttons can stand in the same place.
  const meant = useMeant(ways.map(({ form, values }) => pressed(form, values)).join(" "));
  return (
    <div>
      <Message note={note} />
      <div className="settles">
        {ways.map((way) => {
          const key = pressed(way.form, way.values);
          return asked.has(key) ? (
            <Button key={key} className="small" onClick={onReview}>
              Waiting in Review
            </Button>
          ) : (
            <Button key={key} className="small" busy={busy} onClick={() => meant() && void act(() => ask(way.form, way.values))}>
              {way.label}
            </Button>
          );
        })}
      </div>
    </div>
  );
}
