import { useRef } from "react";
import type { Block, Said as Words } from "./api";
import { Button } from "./parts";
import { FILES } from "./views";

const AT_ONCE = 3; // more than that is a chore

const text = ({ start, said }: Pick<Words, "start" | "said">) =>
  [start, said.map((piece) => (typeof piece === "string" ? piece : piece.text)).join("")].filter(Boolean).join(" ");

/** What nobody has to do. Code found it, by fixed rules, and none of it is in the count. */
export function Reminders({
  block,
  hidden,
  onHide,
  onOpen,
  newFiles,
}: {
  block: Extract<Block, { type: "suggestions" }>;
  hidden: ReadonlySet<string>; // what the person put away. Kept until the page is loaded again
  onHide: (id: string | null) => void; // null: show all of them again
  onOpen: (view: string) => void;
  newFiles: number; // in the person's folder, not added yet
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  const left = block.items.filter((item) => !hidden.has(item.id));
  const away = block.items.length - left.length;
  const later = left.length - AT_ONCE;
  const put = (id: string | null) => {
    onHide(id);
    heading.current?.focus(); // the button that was pressed is gone
  };
  return (
    <section className="band reminders">
      <div className="heading">
        <h2 ref={heading} tabIndex={-1}>
          {block.label}
        </h2>
      </div>
      {block.items.length === 0 && newFiles === 0 && block.none && <p>{block.none}</p>}
      <ul className="lines">
        {newFiles > 0 && (
          <li>
            <div>
              <strong>{newFiles === 1 ? "1 new file is" : `${newFiles} new files are`} in your folder</strong>
              <p className="quiet">Nothing from {newFiles === 1 ? "it" : "them"} is added yet.</p>
            </div>
            <div className="both">
              <Button className="small" onClick={() => onOpen(FILES)}>
                See what is new
              </Button>
            </div>
          </li>
        )}
        {left.slice(0, AT_ONCE).map((item) => (
          <li key={item.id}>
            <div>
              <strong>{item.label}</strong>
              <p className="quiet">{text(item.about)}</p>
            </div>
            <div className="both">
              {item.action && (
                <Button className="small" onClick={() => onOpen(item.opens)}>
                  {item.action}
                </Button>
              )}
              <Button className="link" aria-label={`Hide for now: ${item.label}`} onClick={() => put(item.id)}>
                Hide for now
              </Button>
            </div>
          </li>
        ))}
      </ul>
      {later > 0 && <p className="quiet">{later} more, once one of these is done or hidden.</p>}
      {away > 0 && (
        <p className="quiet">
          {away} hidden until you load this page again.{" "}
          <Button className="link" onClick={() => put(null)}>
            Show again
          </Button>
        </p>
      )}
      <p className="quiet">{text(block.state)}</p>
    </section>
  );
}
