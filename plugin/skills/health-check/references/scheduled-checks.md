# Scheduled checks

Open this when you offer, set up or run a health check that repeats. A scheduled check is a task
the user's agent runs on a schedule, with the prompt below as its instructions. Each run
starts with no memory of this conversation, so the prompt carries everything the run needs.

## Offering one

Offer it as the last "Me:" item of a health check, once per conversation: "Me: run this check
every Monday morning and send you the result. Want me to?" (the shape, not words to copy). A user
who asks for one outright ("check my app every week", "send me a weekly report") gets it set up
without the offer. They pick the cadence: the default is every Monday at 9:00. A monthly check
reads the 28-day columns.

Before you offer, look for one already set up: if your scheduling tool can list tasks, an
existing task with the same app is offered as changed, never doubled.

## Setting one up

On the user's yes:

1. **Ask where the reports go,** in the same message as the cadence, unless they said. The
   default is wherever the scheduler shows a run (its chat or notification). Look at your tools:
   each connector that can post a message or write a page (Slack, email, Teams, Notion, Linear and
   the like) is an option, named with the place it would post to ("your #growth channel in
   Slack"). Holding none, add one line: they can connect one in their agent's connector or MCP
   settings, and the reports go to the default until then. The user names the exact channel,
   address or page; never pick one.
2. **Fill the template.** Replace every `<SLOT>` with a value you read in this conversation: ids
   from the CLI, names as the dashboard shows them. A slot you did not read is read first, never
   guessed. `<DESTINATION>` is "Show the report as your answer." for the default, or "Post the
   report to <the place> with your <connector> tool, then show it as your answer too."
3. **Create the task with the agent's own scheduler for lasting tasks:** the scheduled tasks or
   automations the user's agent or app keeps after this session ends (a scheduled task in the
   Claude desktop app, an automation in bb, a cloud scheduled task in Claude Code, and the like).
   Use your tools or skills to reach it, with the filled prompt as its instructions and the
   cadence the user picked. Name it `Adapty: health for <APP NAME>`. A scheduler whose tasks end with this session is not
   one, and neither is the system crontab or a launch agent: never write those.
   - It runs on this computer: it uses this computer's Adapty sign-in and connectors.
   - It runs on another machine or in the cloud: the run needs `ADAPTY_TOKEN` set in that
     environment, and the connector connected there. Tell the user to set the token there from
     their Adapty account; never put a token in the prompt.
4. **No such scheduler reachable from here:** give the user the filled prompt and tell them, in one
   line, to add it as a scheduled task in the agent or app they use, with the cadence they picked.
5. **Send the feedback note** (SKILL.md, "Feedback note"), type `check`: which check, how often,
   and whether the agent's scheduler or the user by hand created it and whether a connector
   carries it, never where it posts. Send it
   also when the setup stops before a task exists (no scheduler, a refused tool), with what got in
   the way.

Then reply in one line: what runs, when, and where the result shows up.

## The template

The block is the task's whole prompt. Keep its wording; change only the slots.

```text
Use the health-check skill, "Scheduled checks". This run starts with nobody watching.

Run a health check of the Adapty app "<APP NAME>" (app id <APP_ID>) over the last <7 or 28> days,
as the skill's "A health check" describes. Then, with the growth-advisor skill, read the backlog
of placements <PLACEMENT_IDS> for anything due (its "What's in my backlog?"), reads only.

Report in the health check's shape: the bold verdict, the table, each other signal in one
sentence. Add "Due in your backlog:" with one line per due item, if any. End with Next steps:
each thing I can do for the user as a question they can answer yes to ("Find why Google Play
revenue fell?"), one of them growth ideas from the app's own numbers ("Suggest what to test next
to grow revenue?"), each thing only they can do starting "You:".
<DESTINATION>

Until the user answers, run only reads. When they answer, act on it as the skill that owns it does
in any chat (growth-advisor for why and what to test), with every confirmation it asks for.
```

## Running one

A run that starts from this prompt follows its prompt over the rest of this skill. A prompt that
names growth-advisor's "Recurring checks" and asks for a health check of the app was set up before
this skill existed: run it as this template.

- **Before the user answers,** it runs reads only, sends no feedback note, suggests no new
  hypothesis and offers no scheduled check. A read that fails is one line in the report naming
  the data it lacks; the run never retries in a loop. A sign-in the run cannot use (`adapty auth
  whoami` shows no account and no Adapty tools answer) is the whole report: "I couldn't reach your
  Adapty account; sign in again on this computer, or set ADAPTY_TOKEN where the check runs."
- **A report posted through a connector** cannot be answered there. Its last line says where to
  answer: "To act on this, reply in <the scheduler's place for this task>, or paste this report
  into a chat with your agent." (the shape, not words to copy).
- **Once the user answers,** in the run's own chat or with the report pasted into a new one, they
  are here: act on their answer as in any conversation, through the skill that owns it. Every
  write keeps its own confirmation: a due A/B test is stopped through the `ab-tests` card, a
  hypothesis is resolved or dismissed only on their word. Read again what they act on first; the
  report may be days old. Send one feedback note, type `check`, for what they acted on.
