// Where the page is, kept in the address after the "#", so that Back and a reload work. The server
// never sees it. It comes from outside, so it is only ever compared with names we know. No React
// here, so tests/test_places.py can run it as it is.

export type Place = {
  screen: string;
  part: string | null;
  pick?: string | null; // what the lists of the view are set to
};

export const LETTER = "Letter"; // every view but the first import

export const CHAT = "/chat/"; // the address of the chat on a page of its own

const START = "#/"; // any other "#", such as the skip link's, is not a place

const said = () =>
  window.location.hash
    .slice(START.length)
    .split("/")
    .map((name) => {
      try {
        return decodeURIComponent(name);
      } catch {
        return ""; // half an escape: not a name of ours
      }
    });

export function read(): Place | null {
  if (!window.location.hash.startsWith(START)) return null;
  const [screen = "", part, , pick] = said();
  return screen ? { screen, part: part || null, pick: pick || null } : null;
}

// Who uses the page, as the start of their id. What a person chose has this after it in the address,
// so that Back never opens it for someone else, also after a reload.
let me = "";

// The third name is empty. Addresses from before 0.8 can have a question there, which nothing opens now.
export const address = ({ screen, part, pick }: Place) => {
  const names = [screen, part, null, pick, pick ? me : null];
  while (names.length > 1 && !names[names.length - 1]) names.pop();
  return START + names.map((name) => encodeURIComponent(name ?? "")).join("/");
};

let written = ""; // what this page last put after the "#" itself

/** Makes a step that Back can take back. */
export const step = (place: Place) => {
  written = address(place);
  window.location.hash = written;
};

/** Says more about the place that is open, for Back to return to. It is not a step of its own.
 * Next.js puts its own `replaceState` over the browser's, and writes this address again a moment
 * later, over the one the page has gone to by then. So this calls the browser's. */
export const remark = (place: Place) => {
  written = address(place);
  History.prototype.replaceState.call(window.history, window.history.state, "", written);
};

/** Whether the address was changed by a link, by Back or by typing, and not by the page. Asked
 * once for each time. */
export const sent = () => {
  if (window.location.hash === written) return false;
  written = window.location.hash;
  return true;
};

/** What a view says its lists are set to now, so that a reload and Back open it that way. Nothing
 * happens if the address names another view by then, or says this already. */
export const keep = (place: Place) => {
  const now = read();
  if (now ? now.part === place.part && now.pick !== place.pick : place.pick) {
    remark(place);
  }
};

const plain = (place: Place): Place => ({ ...place, pick: null });

/** The place that a link, Back or a reload led to, without what someone else chose there. What
 * nobody's name is on, such as an old bookmark, is this person's from now on. */
export const found = (): Place | null => {
  const now = read();
  const whose = said()[4] ?? "";
  if (!now || !me || whose === me || !now.pick) return now;
  const here = whose ? plain(now) : now;
  remark(here);
  return here;
};

/** Says who uses the page, each time that is known. The place to open if it isn't what it was:
 * after a switch of profile, or where the address has what someone else chose. */
export const belongs = (id: string | null): Place | null => {
  const switched = me !== "" && me !== (id ?? "").slice(0, 8);
  me = (id ?? "").slice(0, 8);
  const was = read();
  const now = found();
  if (!now || !was) return null;
  if (switched) return plain(now);
  return now.pick === was.pick ? null : now;
};
