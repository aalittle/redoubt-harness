import { useContext, useRef, useState, type ReactNode } from "react";
import type { Block, Opens, Said } from "./api";
import { Pressable } from "./parts";
import { Unfolds } from "./SeeRows";

type Go = (to: Opens, question: string) => void;

/** A sentence, and what the pressed one of its amounts is made of, to put under it. An amount with
 * another screen or a closer look opens that, and one with rows unfolds them. */
export function useTold(
  said: Said["said"],
  onPick?: (pick: string) => void,
  onGo?: Go,
): { words: ReactNode; rows: ReactNode } {
  const [open, setOpen] = useState<number | null>(null);
  const pressed = useRef<HTMLElement | null>(null); // where the keyboard goes when the rows close
  const unfold = useContext(Unfolds);
  const close = () => {
    setOpen(null);
    pressed.current?.focus();
  };
  const fact = open === null ? undefined : said[open];
  return {
    words: said.map((piece, index) => {
      if (typeof piece === "string") return piece;
      const { text, pick, rows, opens, question } = piece;
      if (opens !== null && onGo) {
        return (
          <Pressable key={index} onPress={() => onGo(opens, question)}>
            {text}
          </Pressable>
        );
      }
      if (pick !== null && onPick) {
        return (
          <Pressable key={index} onPress={() => onPick(pick)}>
            {text}
          </Pressable>
        );
      }
      if (!rows) return <span key={index}>{text}</span>;
      return (
        <Pressable
          key={index}
          open={open === index}
          onPress={(element) => {
            pressed.current = element;
            setOpen(open === index ? null : index);
          }}
        >
          {text}
        </Pressable>
      );
    }),
    rows: fact !== undefined && typeof fact !== "string" && (
      <div
        className="unfolded"
        onKeyDown={(event) => {
          if (event.key !== "Escape") return;
          event.stopPropagation(); // what is open around these stays
          close();
        }}
      >
        {unfold(fact.question, close)}
      </div>
    ),
  };
}

/** Sentences among a screen's blocks. */
export function Told({
  said,
  onPick,
  onGo,
}: {
  said: Said["said"];
  onPick?: (pick: string) => void;
  onGo?: Go;
}) {
  const { words, rows } = useTold(said, onPick, onGo);
  return (
    <div className="told">
      <p>{words}</p>
      {rows}
    </div>
  );
}

type Of<Name extends Block["type"]> = Extract<Block, { type: Name }>;

function Noted({ item }: { item: Of<"stands_out">["items"][number] }) {
  const { words, rows } = useTold(item.said);
  return (
    <li>
      <p className="what">{words}</p>
      <p className="quiet">{item.detail}</p>
      <p className="quiet">{item.rule}</p>
      {rows}
    </li>
  );
}

/** What fixed rules found, each with the rule that found it. */
export function Stands({ block }: { block: Of<"stands_out"> }) {
  return (
    <section className="stands">
      <h3>{block.label}</h3>
      {block.items.length > 0 ? (
        <ul>
          {block.items.map((item, index) => (
            <Noted key={index} item={item} />
          ))}
        </ul>
      ) : (
        <p>{block.none}</p>
      )}
      <p className="quiet">{block.note}</p>
    </section>
  );
}
