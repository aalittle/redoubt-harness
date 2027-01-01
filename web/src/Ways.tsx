import type { Way } from "./api";
import { pressed, useAsk } from "./AtOnce";
import { Message } from "./messages";
import { Button } from "./parts";
import { useAction } from "./shared";

/** The buttons that settle what a paragraph says. Only an owner is shown them. */
export function Ways({
  ways,
  asked,
  onReview,
}: {
  ways: Way[];
  asked: ReadonlySet<string>; // changes that now wait in To do
  onReview: () => void;
}) {
  const ask = useAsk();
  const { busy, note, act } = useAction();
  return (
    <div>
      <Message note={note} />
      <div className="settles">
        {ways.map((way) => {
          const key = pressed(way.form, way.values);
          return asked.has(key) ? (
            <Button key={key} className="small" onClick={onReview}>
              Waiting in To do
            </Button>
          ) : (
            <Button key={key} className="small" busy={busy} onClick={() => void act(() => ask(way.form, way.values))}>
              {way.label}
            </Button>
          );
        })}
      </div>
    </div>
  );
}
