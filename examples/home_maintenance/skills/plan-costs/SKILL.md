---
name: plan-costs
description: For what the house will cost, a budget, or how much money to put aside.
---
1. Regular work costs what it did the last time. For each row of home.jobs, take the newest cost in home.work with the same job_id that is not null.
2. Count how often each job comes up in the period: 365 / every_days for one year, and at least once.
3. Let the database multiply and add up. One query can do both.
4. Look up the open repairs, where fixed is false, and add up their estimates apart from the regular work.
5. Say the total for regular work, the total for repairs, and which jobs or repairs have no cost in the records. The real cost is that much higher.
