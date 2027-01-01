import { useContext, useRef, useState, type ReactNode } from "react";
import type { Opens, Said } from "./api";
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

/** A sentence is the same one while its numbers come from the same questions. As a key, it keeps what
 * is open under it, and what was said about its buttons, when the figures are read again. */
export const holding = ({ said }: Pick<Said, "said">) =>
  said.map((piece) => (typeof piece === "string" ? "" : piece.question)).join(" ");

/** Sentences among a screen's blocks. */
export function Told({
  start = "",
  said,
  onPick,
  onGo,
  children,
}: {
  start?: string; // the first words, which stand out
  said: Said["said"];
  onPick?: (pick: string) => void;
  onGo?: Go;
  children?: ReactNode; // what settles it, before the rows that were opened
}) {
  const { words, rows } = useTold(said, onPick, onGo);
  return (
    <div className="told">
      <p>
        {start && (
          <>
            <strong>{start}</strong>{" "}
          </>
        )}
        {words}
      </p>
      {children}
      {rows}
    </div>
  );
}
