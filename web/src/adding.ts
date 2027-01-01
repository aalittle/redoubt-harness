// A file on its way in: which one, what was answered about it, and how many of its rows are in. The
// page holds it, so that leaving for another place and coming back finds the same one. None of it is
// kept in the browser: after a reload only the server knows, and only of rows that are going in.

import { useEffect, useRef, useState } from "react";
import { filled, kept } from "./answers";
import { ended, Failed, getQuietly, post, type AddingNow, type FileAdded, type FileQuestion } from "./api";

const EVERY = 400; // milliseconds between looks at how many rows are in

type Answers = Record<string, string>;
/** One in the person's folder. The server reads it there, by the hash of what it holds. */
export type InTheFolder = { name: string; id: string };
type State = {
  file: File | InTheFolder | null;
  question: FileQuestion | null; // null: which file is it?
  answers: Answers;
  reading: { name: string; done: number; of: number } | null;
  added: FileAdded | null; // once it is in: what came of it
  of: number | null; // how many questions there turned out to be
  refused: string; // why nothing was added
  wrong: string; // or what else went wrong, when nobody can be sure of that
  said: string; // how the one before ended, when none of it is in
};
const NOTHING: State = {
  file: null,
  question: null,
  answers: {},
  reading: null,
  added: null,
  of: null,
  refused: "",
  wrong: "",
  said: "",
};

/** The file's bytes as base64, which JSON can carry. */
function read(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("The file can’t be read. Choose it again."));
    reader.onload = () => resolve(String(reader.result).split(",")[1] ?? "");
    reader.readAsDataURL(file);
  });
}

/** `who` is the person here, or null while nobody is. `ready`: they may be asked after. `onIn` runs
 * once rows are in. */
export function useAdding(who: string | null, ready: boolean, onIn: () => void) {
  const [now, setNow] = useState<State>(NOTHING);
  const [busy, setBusy] = useState(false);
  const turn = useRef(0); // the last thing that was asked for. What came of an earlier one is dropped
  const last = useRef(0); // the last one that was sent
  const gone = useRef(false); // the page is not this app's any more
  useEffect(() => {
    gone.current = false;
    return () => {
      gone.current = true;
    };
  }, []);
  const sending = useRef(false); // its own reply will say how it went
  const whose = useRef(who);
  const told = useRef(onIn);
  useEffect(() => {
    told.current = onIn;
  }, [onIn]);

  const drop = (next: State = NOTHING) => {
    turn.current++;
    setBusy(false);
    setNow(next);
  };
  const failed = (error: unknown) => {
    const text = error instanceof Error ? error.message : String(error);
    const sure = error instanceof Failed && error.trouble === null && error.status >= 400 && error.status < 500;
    return sure ? { refused: text, wrong: "" } : { refused: "", wrong: text };
  };
  const isIn = (added: FileAdded | null) => {
    setNow((was) => ({ ...NOTHING, added, of: was.of }));
    ended();
    told.current();
  };

  /** Sends the file with the answers so far. Without `sure` nothing is saved. */
  async function send(answers: Answers, on = 0, sure = false, from: State = now) {
    const { file, question } = from;
    if (!file) return;
    const mine = ++turn.current;
    last.current = mine;
    sending.current = sure;
    setBusy(true);
    setNow({
      ...from,
      answers,
      refused: "",
      wrong: "",
      said: "",
      reading: sure ? { name: file.name, done: 0, of: 0 } : null,
    });
    try {
      const whole = file instanceof File ? { data: await read(file) } : { folder: file.id };
      if (gone.current) return; // to another app, which would get the file
      const body = { values: answers, ...whole, seal: question?.preview?.seal ?? "", sure, name: file.name.slice(-255), on };
      const reply = await post<{ added: FileAdded | null; question: FileQuestion | null }>("/api/import", body, sure);
      if (mine !== turn.current) return;
      turn.current++; // a look at how far it is may still be on its way
      const asked = reply.question;
      if (!asked) return isIn(reply.added);
      setNow((was) => ({ ...was, question: asked, of: asked.of, reading: null, wrong: asked.changed, answers: kept(asked.fields, was.answers) }));
    } catch (error) {
      if (mine !== turn.current) return;
      turn.current++;
      setNow((was) => ({ ...was, question, reading: null, ...failed(error) }));
    } finally {
      if (mine === last.current) {
        setBusy(false);
        sending.current = false;
      }
    }
  }

  const look = async (signal: AbortSignal, mine: number) => {
    const found = (await getQuietly("/api/import", signal)) as AddingNow;
    if (mine !== turn.current) return;
    if (found.state === "working") {
      const { name, done, of } = found;
      return setNow((was) => ({ ...was, reading: { name, done, of } }));
    }
    // Before the server has the file, what it knows is still about the one before.
    if (found.state === "idle" || sending.current) return;
    turn.current++;
    setBusy(false);
    if (found.problem === "") return isIn(found.added);
    setNow((was) => ({ ...was, reading: null, wrong: found.problem }));
  };

  // Rows may be going in since before this page was opened, or one of its tabs asked for them.
  useEffect(() => {
    if (!ready) return;
    const other = who !== null && whose.current !== null && whose.current !== who;
    whose.current = who ?? whose.current;
    if (other) drop(); // what one person was adding is not for the next one
    const gone = new AbortController();
    if (other || turn.current === 0) void look(gone.signal, turn.current).catch(() => undefined);
    return () => gone.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, who]);
  const reading = now.reading !== null;
  useEffect(() => {
    if (!reading) return;
    const gone = new AbortController();
    const timer = window.setInterval(() => void look(gone.signal, turn.current).catch(() => undefined), EVERY);
    return () => {
      gone.abort();
      window.clearInterval(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reading]);

  const { question, answers } = now;
  return {
    ...now,
    busy,
    drop: () => drop(),
    choose: (file: File | null) => drop({ ...NOTHING, file }),
    /** One from the folder, which needs no second press. */
    open: (file: InTheFolder) => void send({}, 0, false, { ...NOTHING, file }),
    /** From question 1, or from the one that is open. */
    next: () => void send(question ? { ...answers, ...filled(question.fields, answers) } : {}, 0, question?.saves ?? false),
    back: () => {
      if (!question) return;
      if (question.back === 1) return drop({ ...now, question: null, refused: "", wrong: "" });
      void send(answers, question.back);
    },
    stop: () => drop({ ...NOTHING, said: "You stopped it. Nothing was added." }),
    /** An answer can change what else is asked. What is typed can't, and would be sent letter by letter. */
    answer: (next: Answers) => {
      const { fields = [], number = 0, saves = false } = question ?? {};
      const picked = fields.some(({ name, options }) => options.length > 0 && next[name] !== answers[name]);
      setNow((was) => ({ ...was, answers: next }));
      if (picked) void send(next, saves ? 0 : number);
    },
    /** The person has seen how it went, or took it out again. */
    another: (said = "") => {
      drop({ ...NOTHING, said });
      void post("/api/import/close", {}, false).catch(() => undefined);
    },
  };
}
export type Adding = ReturnType<typeof useAdding>;
