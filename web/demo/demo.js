// Stands in for the server in the demo on the website. The page is the app's own and sends what it
// always sends; here each request is answered from what a real Redoubt said (recorded.js, made by
// scripts/website_demo.py). Nothing leaves this page, and a reload forgets everything.
(() => {
  const { top: packed, parts } = window.recorded;
  const whole = (value) => {
    if (Array.isArray(value)) return value.map(whole);
    if (value === null || typeof value !== "object") return value;
    if ("$" in value) return whole(parts[value.$]);
    return Object.fromEntries(Object.entries(value).map(([name, inner]) => [name, whole(inner)]));
  };
  const copy = (value) => JSON.parse(JSON.stringify(value));
  const open = (value) => ("$" in value ? parts[value.$] : value); // one step, as most is never needed
  const top = open(packed);
  const always = whole(top.always);
  const changes = whole(top.changes);
  const answers = whole(top.answers);

  // The day of the recording, for as long as the page is open, so that "35 days late" stays true.
  const Real = Date;
  const ahead = Real.now() - new Real(`${answers.day}T12:00:00`).getTime();
  window.Date = class extends Real {
    constructor(...given) {
      if (given.length > 0) super(...given);
      else super(Real.now() - ahead);
    }
    static now() {
      return Real.now() - ahead;
    }
  };
  const now = () => new Date().toISOString();

  const STEP = 1100; // milliseconds for each thing the model did, so that it can be read
  const NOT_HERE = "This isn’t in the demo, so nothing was changed. The demo saves what the chat and Review suggest.";
  const NO_ANSWER = "The demo has no answer to that. It has those to the questions that it offers.";

  // --- what a visitor did ---
  const names = Object.keys(changes);
  const is = Object.fromEntries(names.map((name) => [name, "not asked"])); // or waiting, saved
  const asks = Object.fromEntries(names.map((name) => [name, 0])); // how often it was asked for
  const ended = {}; // rejected or saved, by the proposal's id
  const decided = []; // the newest first
  const ran = []; // the questions asked in Ask, the newest first
  const looks = {}; // by what is looked into: when it began, and where it was stopped
  let talk = newTalk();

  function newTalk() {
    return { id: crypto.randomUUID(), turns: [] };
  }
  const state = () => names.filter((name) => is[name] === "saved").join(" ");
  const page = (address) => {
    const found = open(open(top.states)[state()])[address];
    return found && whole(found);
  };
  const waiting = () => names.filter((name) => is[name] === "waiting");

  // A change can be asked for again after a no or an Undo. Each time is a proposal with its own id.
  const nth = (id, count) => (count < 2 ? id : count.toString(16).padStart(8, "0") + id.slice(8));
  const change = (name, count = asks[name]) => {
    const ids = [changes[name].proposal.id, changes[name].undo.proposal];
    return JSON.parse(ids.reduce((text, id) => text.replaceAll(id, nth(id, count)), JSON.stringify(changes[name])));
  };
  /** The change that has this id, or whose Undo has it. */
  const withId = (id) => {
    for (const name of names) {
      for (let count = 1; count <= asks[name]; count += 1) {
        if (nth(changes[name].proposal.id, count) === id) return { name, count, back: false };
        if (nth(changes[name].undo.proposal, count) === id) return { name, count, back: true };
      }
    }
    return null;
  };
  const isNow = (found, how) => found !== null && found.count === asks[found.name] && is[found.name] === how;
  const ask = (name) => {
    asks[name] += 1;
    is[name] = "waiting";
  };

  const refuse = (error, status = 409) => ({ status, body: { error } });
  const settle = (name, how) => {
    const { proposal, rejected, saved, decided: record } = change(name);
    ended[proposal.id] = how === "approve" ? "saved" : "rejected";
    is[name] = how === "approve" ? "saved" : "not asked";
    decided.unshift({ ...record, decision: how === "approve" ? "approved" : "rejected", decided_at: now(), changes: how === "approve" ? record.changes : 0 });
    for (const turn of talk.turns) if (turn.name === name && !turn.became) turn.became = how === "approve" ? "saved" : "not saved";
    return how === "approve" ? saved : rejected;
  };
  const undo = (name) => {
    is[name] = "not asked";
    const { decided: record, undo: back, undone } = change(name);
    decided.unshift({ ...record, id: back.proposal, kind: "taken_back", decision: "approved", decided_at: now() });
    for (const turn of talk.turns) if (turn.name === name && turn.became === "saved") turn.became = "undone";
    return undone;
  };

  // --- the parts of the server that depend on it ---
  const needs = () => {
    const found = page("/api/needs");
    const many = waiting().length;
    if (many === 0) return found;
    const said = many === 1 ? "1 change waits for approval." : `${many} changes wait for approval.`;
    return { count: found.count + many, said: [...found.said, said], last: null };
  };
  const promises = () => {
    const found = copy(always["/api/promises"]);
    found.changes = { waiting: waiting().length, decided, decided_total: decided.length, imports: 0 };
    found.runs = { total: 0, by_route: {} }; // no model runs in the demo
    return found;
  };

  /** How many of the steps can be seen by now, and whether that was all. */
  const along = (began, steps) => {
    const seen = Math.floor((Real.now() - began) / STEP);
    return { seen: Math.min(seen, steps), ended: seen > steps };
  };
  const chat = () => {
    const turns = talk.turns.map(({ asked, name, became, began, stopped }) => {
      const { turn } = answers.chat[asked];
      const { seen, ended } = along(began, turn.steps.length);
      const shown = { ...turn, at: new Real(began - ahead).toISOString(), next: [], change: null, decided: null, undo: null };
      if (stopped) return { ...shown, steps: turn.steps.slice(0, stopped.seen), answer: "", opens: [], run_id: null, working: false, problem: "You stopped it." };
      if (!ended) return { ...shown, steps: turn.steps.slice(0, seen), answer: "", opens: [], run_id: null, working: true };
      if (name) {
        if (!became && is[name] === "waiting") shown.change = change(name).proposal;
        shown.decided = became ?? null;
        if (became === "saved") shown.undo = { form: "taken_back", change: change(name).proposal.id };
      }
      return shown;
    });
    const left = Object.keys(answers.chat).filter((question) => !talk.turns.some(({ asked, stopped }) => asked === question && !stopped) && can(question));
    const last = turns.at(-1);
    if (last && !last.working) last.next = left;
    return { ...always["/api/chat"], id: talk.id, turns, busy: last?.working ?? false, examples: left };
  };
  /** A change that waits or is saved can't be asked for a second time. */
  const can = (question) => {
    const name = madeBy(question);
    return !name || is[name] === "not asked";
  };
  const madeBy = (question) => names.find((name) => answers.changes[name]?.from === question);
  /** The model proposes it once the answer is there. */
  const propose = (name, began, steps) => setTimeout(() => {
    if (is[name] === "not asked") ask(name);
  }, began + STEP * (steps + 1) - Real.now());

  const looked = (pick) => {
    const one = Object.values(answers.looks).find((look) => look.pick === pick);
    if (!one) return refuse("that can't be looked into", 404);
    const has = new Set(Object.values(answers.looks).map((look) => look.pick));
    const full = { ...one.look, suggests: [], follows: [], follow_ups: false, ways: one.look.ways.filter((way) => has.has(way.pick)) };
    const { began, stopped } = looks[pick] ?? {};
    if (stopped) return { ...full, at: new Real(began - ahead).toISOString(), working: false, stopped: true, found: null, steps: full.steps.slice(0, stopped.seen) };
    const { seen, ended } = began ? along(began, full.steps.length) : { seen: 0, ended: true };
    if (began && ended) return { ...full, at: new Real(began - ahead).toISOString(), found: { ...full.found, drafts: [] } };
    return { ...full, at: began ? new Real(began - ahead).toISOString() : null, working: Boolean(began), found: null, steps: full.steps.slice(0, seen) };
  };
  const run = (id) => {
    const found = withId(id);
    if (found) return change(found.name, found.count).steps[found.back ? "undone" : (ended[id] ?? "waiting")];
    const told = [
      ...Object.values(answers.chat).map((one) => [one.turn.run_id, one]),
      ...Object.values(answers.looks).flatMap((one) => [[one.look.found.run_id, one], [one.look.found.tried, one.tried]]),
    ].find(([of]) => of === id)?.[1];
    return told ? { sections: told.sections, run: told.run } : always[`/api/runs/${id}`];
  };

  // --- each request ---
  const get = (path, query, address) => {
    if (path === "/api/needs") return needs();
    if (path === "/api/promises") return promises();
    if (path === "/api/proposals") return { proposals: waiting().map((name) => change(name).proposal) };
    if (path === "/api/chat") return chat();
    if (path === "/api/chats") return { chats: [], total: 0 };
    if (path === "/api/runs") return { runs: ran };
    if (path === "/api/look") return looked(query.get("pick"));
    const id = /^\/api\/runs\/([^/]+)$/.exec(path)?.[1];
    return (id ? run(id) : (page(address) ?? always[address])) ?? refuse("That isn’t in the demo.", 404);
  };
  const same = (one, other) => JSON.stringify(Object.entries(one ?? {}).sort()) === JSON.stringify(Object.entries(other ?? {}).sort());
  const post = (path, body) => {
    const form = /^\/api\/forms\/(.+)$/.exec(path)?.[1];
    if (form === "taken_back") {
      const found = withId(body.values.change);
      return isNow(found, "saved") && !found.back ? change(found.name).undo : refuse("This was undone already, or it can’t be undone.");
    }
    if (form) {
      for (const name of names) {
        const one = changes[name];
        const late = one.form === form && same(one.values, body.values);
        const quick = one.at_once?.form === form && same(one.at_once.values, body.values);
        if (!late && !quick) continue;
        if (is[name] !== "not asked") return refuse(is[name] === "saved" ? "This is done already." : "This waits in Review already.");
        ask(name);
        return quick ? change(name).at_once.asked : change(name).asked;
      }
      return refuse(NOT_HERE);
    }
    const [, id, how] = /^\/api\/proposals\/([^/]+)\/(approve|reject)$/.exec(path) ?? [];
    if (id) {
      const found = withId(id);
      if (found?.back && isNow(found, "saved")) return undo(found.name);
      return isNow(found, "waiting") && !found.back ? settle(found.name, how) : refuse("This was decided already.");
    }
    if (path === "/api/visit") return always[path];
    if (path === "/api/chat") {
      if (!(body.text in answers.chat)) return refuse(NO_ANSWER);
      const began = Real.now();
      const name = madeBy(body.text);
      const { length } = answers.chat[body.text].turn.steps;
      talk.turns.push({ asked: body.text, name, began, timer: name && propose(name, began, length) });
      return { started: true };
    }
    if (path === "/api/chat/stop") {
      const last = talk.turns.at(-1);
      const { seen, ended: over } = last ? along(last.began, answers.chat[last.asked].turn.steps.length) : { ended: true };
      if (over || last.stopped) return refuse("It has ended already.");
      clearTimeout(last.timer);
      last.stopped = { seen };
      return { stopping: true };
    }
    if (path === "/api/look/stop") {
      const look = looks[body.pick];
      const found = Object.values(answers.looks).find((known) => known.pick === body.pick);
      const { seen, ended: over } = look ? along(look.began, found.look.steps.length) : { ended: true };
      if (over || look.stopped) return refuse("It has ended already.");
      clearTimeout(look.timer);
      look.stopped = { seen };
      return { stopping: true };
    }
    if (path === "/api/chat/new") {
      talk = newTalk();
      return { done: true };
    }
    if (path === "/api/ask") {
      const found = page(`ask ${body.question}`);
      if (!found || Object.keys(body.corrections).length > 0) return refuse(NO_ANSWER);
      const made = found.run_id ?? found.told;
      const kept = made && always[`/api/runs/${made}`]?.run;
      if (kept && !ran.some((one) => one.id === kept.id)) ran.unshift({ ...kept, at: now() });
      return found;
    }
    const again = /^\/api\/runs\/([^/]+)\/answer$/.exec(path)?.[1];
    if (again) return page(`ask ${always[`/api/runs/${again}`]?.run.input}`) ?? refuse(NO_ANSWER);
    if (path === "/api/look") {
      const one = Object.entries(answers.looks).find(([, look]) => look.pick === body.pick);
      if (!one) return refuse(NO_ANSWER);
      const began = Real.now();
      const name = names.find((known) => answers.changes[known]?.from === one[0]);
      clearTimeout(looks[body.pick]?.timer);
      looks[body.pick] = { began, timer: name && propose(name, began, one[1].look.steps.length) };
      return { started: true, opens: null };
    }
    return refuse(NOT_HERE);
  };

  // A link into the app has the address it would have on a server, so a new tab would find nothing.
  for (const kind of ["click", "auxclick"]) {
    document.addEventListener(kind, (event) => {
      const link = event.target instanceof Element && event.target.closest('a[href^="/"]');
      if (link && (kind === "auxclick" || event.metaKey || event.ctrlKey || event.shiftKey)) event.preventDefault();
    }, true);
  }
  if (window.top === window) window.location.replace("../"); // the line above the app says what this is

  window.fetch = async (address, options = {}) => {
    await new Promise((resolve) => setTimeout(resolve, 60)); // as long as the real one takes, about
    options.signal?.throwIfAborted();
    const at = new URL(String(address), "http://demo");
    const path = at.pathname.replace(/^\/api\/apps\/[a-z0-9_]+\//, "/api/");
    const found = options.method === "POST" ? post(path, JSON.parse(options.body ?? "{}")) : get(path, at.searchParams, path + at.search);
    const { status, body } = found.status >= 400 ? found : { status: 200, body: found };
    return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
  };
})();
