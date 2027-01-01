# ADR 0176: The last app's page stays until the next one can be seen

Status: accepted, Jan 1, 2027 (#156). Adds to [ADR 0166](0166-a-bar-with-the-apps.md).

## Context

When another app is opened, the last one's page is taken away first, and sends what it still has to save (ADR 0166, points 3 to 5). Until the next one was drawn, the window was blank: in a container, with made-up data, the page for 243 to 594 ms and the side for 113 to 225 ms.

Two apps can't be live at once. The page is in one app, and a late reply to the last one is dropped. That protects a change from going to the wrong app.

## Decision

1. **A picture of the last page stands there,** a copy of its elements, made just before it goes. The app itself is as gone as before. The copy is `inert` and hidden from a screen reader, and it asks for nothing. A press on it does nothing: while it stands, the page under it takes no press from a mouse or a finger, because nobody can see what they would press. A keyboard still reaches that page.
2. **The next page is drawn under it.** The picture goes when that page has its places and something to read, and nothing in it waits. After 1.5 seconds it goes anyway, and the page shows its own sign that it waits.
3. **The bar names the next app at once.** The colors change with the page, all together. The copy keeps the last ones.
4. **After 0.2 seconds the copy gets paler,** so that nobody takes it for the page. A screen reader hears that the page is being opened.
5. **Then it fades out over 120 ms,** when a mouse or a finger asked for it. With a keyboard, with Back, and where the person asked for less motion, it goes at once. The page's own first movements are ended at that moment, or it would start at nothing.

## Rejected

- **Keeping the last app alive until the next one is there.** Each request would have to say which app it is for, in every part of the page.
- **React's `ViewTransition`, or the browser's.** They change from one picture to the next once the next is there. They would hold the whole window still meanwhile, the bar too.
- **A skeleton.** It is one more picture that has to look like each app's page.

## Consequences

- A page that is slow to settle is seen later than before, by as much as it took to fill. It isn't seen half filled. In the same kind of container the copy stood for 219 to 367 ms before the sample app's page, and for 650 to 1,000 ms before a larger one.
- Pages inside an app are as before. They were blank for about 65 to 100 ms.
