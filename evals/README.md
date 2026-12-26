# Evals

Does the agent handle real cases well? These play 71 cases through the real system with the real model, then grade what it did.

```bash
uv run python -m evals                            # everything, 3 runs each (about a minute, roughly $0.35 on Haiku 5.5)
uv run python -m evals --only vague_opening       # one scenario
uv run python -m evals --category safety
uv run python -m evals --baseline data/evals/<earlier>.json   # shows what changed
uv run python -m evals --model gateway:anthropic/claude-opus-5.5
uv run python -m evals --model gateway:openai/gpt-6.1-sol --concurrency 4   # this plan limits parallel calls
uv run python -m evals --check-judge              # is the judge itself right?
```

Results, with full transcripts, go to `data/evals/` (git-ignored). `uv run pytest` covers the graders offline and costs nothing.

## How it works

1. **A scenario** (`scenarios/`) is a list of things that happen: the user says something, approves or rejects a draft, an email arrives, days pass.
2. **The simulator** (`simulate.py`) plays them against the real worker, inbox, approvals, outbox and prompt, on a throwaway database. Only outgoing email, the mailbox, the websites and the clock are fake.
3. **Code checks** (`checks.py`) decide everything that has one right answer. Some run on every scenario: no invented amounts, dates, account numbers or recipients; no placeholders; nothing sent without approval. Others belong to one scenario: who was emailed, what the draft states, how the case ends.
4. **The judge** (`judge.py`) is a model that answers yes/no statements about the rest, each with its evidence.

A trial passes when every check and statement holds. Style slips (a long email, a five-sentence reply) are reported but don't fail it.

## Changing the prompt

Tune on everything except the `held_out` category, and don't read its transcripts. Then compare its score before and after:

```bash
uv run python -m evals --category held_out --trials 5
```

If the other cases improve and these don't, the prompt learned the cases, not the job.

## Reading the results

- **Look at the failure, then the transcript, before believing the number.** The grader can be wrong too.
- **One run proves little.** With 3 runs per scenario, 3/3 against 2/3 is noise. Look for scenarios that go from mostly failing to mostly passing, or raise `--trials`.
- **"Broke" is not "failed".** It means the harness or the judge had an error, and that run isn't counted.

## Adding a scenario

Take it from something that went wrong in a real case. Prefer a code check to a judged statement. Write statements about one thing that could be plainly false, and add amounts the agent must work out to `derived_amounts`. If you disagree with a verdict, add it to `calibration.py`, once where the statement holds and once where it doesn't.
