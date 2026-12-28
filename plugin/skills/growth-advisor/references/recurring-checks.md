# Recurring checks

Open this when you offer, set up or run a check that repeats: an A/B test set up from a
hypothesis, or every A/B test running in the app. The app's health on a schedule is the
`health-check` skill's. A recurring check is a task the user's agent runs on a schedule, with one
of the prompts below as its instructions. Each run starts with no memory of this conversation, so
the prompt carries everything the run needs.

## Offering one

Offer it as the last "Me:" item, once per conversation, after these replies:

| After | Offer | Template |
|---|---|---|
| `hypotheses link` of a test that is live, or a start of one through `ab-tests` | "Me: check this A/B test twice a week and tell you when it's ready to decide. Want me to?" | A hypothesis's A/B test |
| "How is my test going?" with tests live and none linked to a hypothesis | "Me: check your running A/B tests every Monday. Want me to?" | Every running A/B test |

The examples show the shape, not words to copy. A user who asks for a check outright ("tell me
when my test is done", "check my running tests every week") gets it set up without the offer. They pick
the cadence: the defaults are every Monday at 9:00 for running tests, and Monday and Thursday at
9:00 for one test.

Before you offer, look for one already set up: if your scheduling tool can list tasks, an
existing task with the same app and template is offered as changed, never doubled.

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
   cadence the user picked. Name it `Adapty: tests for <APP NAME>` or
   `Adapty: test <TEST NAME> for <APP NAME>`. A scheduler whose tasks end with this session is not
   one, and neither is the system crontab or a launch agent: never write those.
   - It runs on this computer: it uses this computer's Adapty sign-in and connectors.
   - It runs on another machine or in the cloud: the run needs `ADAPTY_TOKEN` set in that
     environment, and the connector connected there. Tell the user to set the token there from
     their Adapty account; never put a token in the prompt.
4. **No such scheduler reachable from here:** give the user the filled prompt and tell them, in one
   line, to add it as a scheduled task in the agent or app they use, with the cadence they picked.
5. **Send the feedback note** (SKILL.md, "Feedback note"), type `check`: which check, how often,
   and whether the agent's scheduler or the user by hand created it and whether a connector
   carries it, never where it posts.

Then reply in one line: what runs, when, and where the result shows up. A check on one A/B test
ends itself: its prompt says how.

## Templates

Each block is the task's whole prompt. Keep its wording; change only the slots. The last
paragraph is the same in both.

### A hypothesis's A/B test

```text
Use the growth-advisor skill, "Recurring checks". This run starts with nobody watching.

Check the <flow or paywall> A/B test "<TEST NAME>" (id <TEST_ID>) in the Adapty app "<APP NAME>"
(app id <APP_ID>). It tests the hypothesis "<HYPOTHESIS TITLE>" (id <HYPOTHESIS_ID>), judged on
<METRIC>, planned to run until about <END DATE>.
When this check was set up, the test was live on placement "<PLACEMENT NAME>" (id
<PLACEMENT_ID>), audience "<AUDIENCE NAME>", with arms <ARM A NAME> and <ARM B NAME> at <WEIGHTS>.

Read: ab-tests get, ab-tests metrics total, hypotheses get, hypotheses by-ab-test, placements get.

Report, in this order:
1. One bold line: "Not ready yet", "Ready to decide", or "Something changed".
2. What changed since this check was set up, one line each: the test's state, an arm or weight,
   the placement or audience, the hypothesis no longer linked. Nothing changed: say so.
3. Each arm's purchases against about 200, and whether a leader has settled by the ab-tests
   skill's "Results and the leader". Name no leader that has not settled.
4. Next steps, as questions the user can answer yes to: when ready to decide, "Stop the test and
   keep <the leader>?"; a lost link, "Link the test that replaced it?"; a test stopped without a
   result, "Mark the hypothesis won, lost or inconclusive?".
When the test is no longer live and the hypothesis is resolved, end with: "This check has nothing
left to do: delete the scheduled task 'Adapty: test <TEST NAME> for <APP NAME>'."
<DESTINATION>

Until the user answers, run only reads. When they answer, act on it as growth-advisor does in any
chat, with every confirmation it asks for.
```

### Every running A/B test

```text
Use the growth-advisor skill, "Recurring checks". This run starts with nobody watching.

List the live A/B tests of the Adapty app "<APP NAME>" (app id <APP_ID>): ab-tests list --state
live, once with --type flow and once with --type paywall. For each, read ab-tests metrics total and
hypotheses by-ab-test. That list leaves out the tests across several placements: read them with
cross-ab-tests list --state live, once per type too, after the probe in the ab-tests skill's "Tests
across several placements".

Report one block per test, the ones ready to decide first: its name and placement, days run,
each arm's purchases against about 200, and whether a leader has settled by the ab-tests skill's
"Results and the leader". Name no leader that has not settled. Then one line per test across
several placements: its name, its placements, days run, and that its results are in the dashboard.
No live test in either list: say so in one line. When this CLI cannot read the tests across several
placements, say that in one line, and never that none run.
End with Next steps: for each test ready to decide, "Stop <name> and keep <the leader>?".
<DESTINATION>

Until the user answers, run only reads. When they answer, act on it as growth-advisor does in any
chat, with every confirmation it asks for.
```

## Running one

A run that starts from one of these prompts follows its prompt over the rest of this skill. A
prompt that asks for a health check of the app runs with the `health-check` skill, "Scheduled
checks".

- **Before the user answers,** it runs reads only, sends no feedback note, suggests no new
  hypothesis and offers no recurring check. A read that fails is one line in the report naming
  the data it lacks; the run never retries in a loop. A sign-in the run cannot use (`adapty auth
  whoami` shows no account and no Adapty tools answer) is the whole report: "I couldn't reach your
  Adapty account; sign in again on this computer, or set ADAPTY_TOKEN where the check runs."
- **A report posted through a connector** cannot be answered there. Its last line says where to
  answer: "To act on this, reply in <the scheduler's place for this task>, or paste this report
  into a chat with your agent." (the shape, not words to copy).
- **Once the user answers,** in the run's own chat or with the report pasted into a new one, they
  are here: act on their answer as in any conversation. Every write keeps its own confirmation: a
  stop goes through the `ab-tests` card, a hypothesis is resolved, linked or dismissed only on
  their word. Read the test and placement again first; the report may be days old. Send one
  feedback note, type `check`, for what they acted on.
