---
name: what-to-do-first
description: For what matters most, what to do first, what is an emergency, or what can wait.
---
1. Look up the regular work that is late: home.jobs where last_done is null or last_done + every_days < current_date. One with no last_done was never done, so it is due now. Take item, job, risk, details and how many days it is late.
2. Look up the repairs that are not fixed: home.repairs where fixed is false. Take item, repair, details, noticed_on and priority.
3. Look up what people noticed: home.noticed, the newest first. Take item, noticed_on and said.
4. Put danger to people first, then damage to the house, then cost, then comfort. A problem that came back, or gets worse, comes before the same kind of problem that was seen once. What somebody noticed can matter more than a date. A note that all is well is no reason.
5. Name one thing to do first, and the notes or dates that are the reason. Then say what can wait.
