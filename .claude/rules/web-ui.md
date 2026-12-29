---
paths:
  - "web/src/**"
  - "examples/**/letter.py"
  - "examples/**/today.py"
  - "examples/**/*screen*.py"
---

# Web UI rules

For any agent that builds or changes a screen. Read them before you start, and run the review at the end before you call a screen done.

Each rule ends with where it comes from and how it is checked:

- **S** a standard (WCAG 2.2, or Google's Web Vitals). **R** research. **T** what a team known for its web apps publishes. **J** judgment: change it if you have a reason, and say so.
- **script** `scripts/ui_check.py` finds it. **browser** needs the running page. **look** needs a person or a fresh reviewer.

## Before you build

Write these four lines in the issue or the pull request. If you can't, ask.

1. Who opens this screen, how often, and what they want to be done with.
2. The one thing they should see or do first.
3. What they press most, and how many presses it takes now.
4. Every state it can be in (rule 15).

Then look for a component that already does it. Reuse it before you write a new one.

## One clear job

1. **A screen has one job.** Name it in one sentence. A second job gets its own screen or waits behind a press. (J, look)
2. **Answer first, then what needs the person, then the rest.** What waits for them is never below a chart. (J, look)
3. **One main button in the window at a time**, wherever the person has scrolled to. The most important action gets the strongest style, and nothing else has it. Menus, borders and labels are quieter than the content. (T, look)
4. **Use the pattern people already know.** People judge a page in 17 to 50 ms, and rate simple and familiar ones higher. A new pattern has to beat the known one at the job, not only look different. (R, look)
5. **Everything on the screen earns its place.** For each label, icon, line and help mark, ask what the person would do differently without it. If nothing, remove it. (T, look)

## Fast

6. **Something visible changes within 100 ms of every press.** Under 0.1 second it feels like the person did it. (R, browser)
7. **LCP 2.5 s or less, INP 200 ms or less, CLS 0.1 or less**, for 75% of visits, phone and desktop apart. In the lab, use Total Blocking Time in place of INP. (S, browser)
8. **Match the sign to the wait.** Under about 200 ms, show none. After that, a skeleton or spinner that stays at least 300 ms. Over 10 seconds, say how far it is, and give a way to stop. Keep the old content on the page while new content loads. (R and T, browser)
9. **Show the result of a change that can be undone before the server answers.** If it fails, put it back and say why. (T, browser)
10. **Nothing moves under the pointer.** A message, a banner or a late number gets reserved room, or floats. It never pushes down the thing that was just pressed. (S for the total, J for the rest, browser)

## Safe to use

11. **The same action works the same way everywhere.** One way to save, one word for it, one place for its message. Before you add a save, find how that change is saved on other screens. (S 3.2.4 for names, J for the rest, look)
12. **Ask in proportion to what can't be undone.**
    - Can be undone: do it at once, say what was done, offer Undo.
    - Many things at once, or a large effect: show what will change, then one confirm on the same screen.
    - Can't be undone: confirm, name what will be lost, and put the act on the button ("Erase this note"). Never "OK" or "Yes".
    - Never confirm a routine action. People learn to press without reading.

    A change to stored data must be undoable, checked or confirmed. (S 3.3.4, R, look, script for browser dialogs)
13. **Never lose or change what a person typed, chose or ticked.** It survives an error, new data, a change to another list and a look at another view. If a reload or closing would lose it, warn first. (T, browser)
14. **An error says what happened, what was and wasn't saved, and the one thing to do next.** It stands beside its cause, in plain words, and keeps what was typed. (S 3.3.1 and 3.3.3, T, look)
15. **Design every state:** loading, empty, one item, too many items, very long names, error, offline, old data, no permission. "I can't tell" never looks like zero or "nothing waiting". (T, browser)

## For every person and every input

16. **All of it works with a keyboard alone**, in the order it reads. Use real buttons and links before roles. (S 2.1.1 and 2.4.3, script and browser)
17. **Focus is always visible, never covered and never lost.** A control that is disabled while it holds focus loses it, so use `aria-disabled` and ignore the press while saving. When a control goes away, move focus to what replaced it. (S 2.4.7 and 2.4.11, script and browser)
18. **Targets are at least 24 by 24 px.** Aim for 44 on touch screens. (S 2.5.8, browser)
19. **Contrast is at least 4.5:1 for text, and 3:1 for large text, controls and the parts of a chart that need to be seen.** Check light and dark apart. (S 1.4.3 and 1.4.11, script and browser)
20. **Color never carries a meaning alone.** Add a word, a shape or a pattern. A chart also has its numbers as text. (S 1.4.1, look)
21. **Results that appear without a page load are announced** with a status region. (S 4.1.3, browser)
22. **It works at 320 px wide and at 400% zoom** with no sideways scroll, apart from tables and charts. Never block zoom. (S 1.4.10, script and browser)
23. **Honor "reduce motion"** in the system settings. (T, browser)
24. **Each view has its own address and its own browser title.** Back, reload and a bookmark all lead to the same place, at the same scroll position. (S 2.4.2, T, script for titles and browser)
25. **What is done often is short.** For work that repeats per item, aim for one press per item, Tab included, with focus moving to the next item by itself. Count the presses before and after. (J, browser)

## Consistent

26. **Colors, sizes and spacing come from named variables.** No raw value in a component. At most 8 text sizes, 3 weights, 12 spacing steps, 4 corner sizes and 3 border widths in the whole app. If a screen needs a new one, change the scale and not the screen. (T for the variables, J for the limits, script)
27. **Everything lines up with something.** Numbers in a column share a right edge and use `tabular-nums`. One format for money and one for dates, on every screen. (T, look)
28. **Motion shows cause and effect, or isn't there.** None on what people do many times a day or by keyboard. Animate `transform` and `opacity`, and never `transition: all`. (T, script and look)
29. **Use the person's words.** No names from the code, no ids, no column names, no commands to run where a button could do it. A button says what it will do. One name per thing, everywhere. (T, look)

## Where a model is involved

30. **Say what the model did, how sure it is and why, and make it easy to correct, dismiss or stop.** Say before a press what it will change. Mark a guess as a guess until a person confirms it. (R, look)

## Delight

31. **Motion is over before anyone waits for it.** A press shows within 100 ms. What opens or closes takes up to 300 ms, and a routine confirm 120 to 180 ms by mouse or touch, and none by keyboard. Only two things may take up to 800 ms: bars that move to new amounts, and a rare moment in the design. Give that time a variable named `--moment-` and what it is for, so that the script can tell them apart. The next press works while something moves. (T for 300 ms, J for the rest, script and browser)
32. **Build only the moments that the design has.** Never add a celebration, a sound, a streak, a badge or a joke of your own. If you see a good place for one, name it in the pull request. A moment says the same thing in words, is true after a reload, and doesn't play again. (J, look)
33. **Never style an amount as good or bad.** No green for less, no red for more, no praise and no alarm. Color says what something is, such as chosen, unsure or failed. (J, look)

## The review, before you say "done"

Do all seven. Paste the evidence. For anything you couldn't run, write **not checked** and why. Never write "passes" from reading code alone where the rule says browser.

1. **Script.** Run `uv run python scripts/ui_check.py web/src --baseline scripts/ui_baseline.json` and paste the output. Nothing may get worse. `scripts/check.sh` runs it too.
2. **Browser checks.** Run axe on each state, and Lighthouse for LCP, CLS and Total Blocking Time. axe finds a bit over half of accessibility issues by count, so a clean run isn't the end.
3. **Screenshots.** Take each state at 390 px and 1440 px, light and dark, first with normal data and then with the worst: long names, no rows, 500 rows, negative amounts. Open every picture and look for the five faults that agents make most: large empty areas, numbers that disagree with the text or chart beside them, uneven spacing, things that overlap, and things cut off.
4. **Walk the job.** Do the screen's job from start to end with the keyboard only. Count the presses. Write down each time you had to stop and think.
5. **Break it.** Stop the server, slow the network, reload halfway through typing, tick some rows and then change a list, go Back, and open it as someone who may only look.
6. **Compare.** Put the old and new screenshots side by side and say which is better for the job in line 1, and why. If you can't say, it isn't better yet.
7. **Two fresh reviewers.** Give one new agent these rules, the four lines and the screenshots. Give another the four lines and the screenshots, and no rules: it finds missing and hidden features, which rules don't cover. Tell neither your reasons. Ask both only for faults that would slow, mislead or stop the person. Fix those.

End with one table: rule, pass, fail or not checked, evidence. Only list rules that apply. A person then uses the screen for real work, because no agent can say that it feels right.

## If rules disagree

The order is: the project's safety rules, S, what this screen's job needs, R, T, J. Say in the pull request which rule you broke and why.

---

## Only for Redoubt

It fits the rules in `CLAUDE.md` and adds to them. The part above it works for any web app.

- **"Save at once" still goes through an approval.** Rule 9 and rule 12 never mean a direct write. The press proposes and calls `approvals.approve()`, with a trace, an entry in the write log and an Undo.
- **A model's guess is never saved until a person confirms that one guess**. Rule 25 makes this faster by key. It never adds a button that confirms them all.
- **Text from a model or a file is plain text.** No markdown and no HTML.
- **Screenshots and test data use made-up data only.** Never anybody's own.
- **No app's words in `web/src/`.** They come from the pack, so rule 29 is mostly checked in the pack's Python: labels, column names and messages.
- **The design is in `docs/design/`** (ADR 0109): the tokens, the parts and the moments. Rule 32 means its seven moments and no others.
- **Buttons, fields, lists and tick boxes come from `web/src/parts.tsx`.** Give a button `off="Tick a row first."` for one that can't be used yet, and `busy` while something is being saved. Only one on a page is `main`. What the app says about itself comes from `web/src/messages.tsx`: saved with Undo, a question, nothing here, a failure, a wait, a guess, and "Redoubt can't tell yet". `tests/test_parts.py` and `tests/test_messages.py` check this.
- **The page stores nothing in the browser**. So rule 13 means keeping drafts in memory above the view that shows them, and warning before a reload.
- **The bar holds the views** (ADR 0065). A new view goes in `web/src/views.ts` with a plain name.
- **The "i" is for the steps view and for figures that need explaining,** and not for every heading. `CLAUDE.md` asks for it on inspector elements only.
- **axe, Lighthouse and a browser driver are new dependencies.** They need a reason in the pull request and a pinned version. Until they are in, mark those checks **not checked**.
