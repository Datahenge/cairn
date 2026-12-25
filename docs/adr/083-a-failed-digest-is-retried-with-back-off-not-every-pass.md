---
status: authoritative
owner: technical
purpose: ADR-083 — after a failed converge, the same digest is retried with back-off rather than on every timer pass
---

# ADR-083 — A failed digest is retried with back-off, not on every pass

**Proposed:** 2026-11-24 by Jack O'Regan Kenny, as pull request #3. **Decided:** 2026-12-25
(Brian accepted it, to be reimplemented on `version-16`).

**Adds:** `BR-DEPLOY-027`. **Relates to:** `ADR-025`, `ADR-026`, `ADR-081`, `ADR-082`.

## Context

A failed converge halts and reports (`ADR-025`). Nothing stops the next timer pass from trying
the same digest again, because the environment tag still names it. Checked against the code on
2026-12-25, with the test suite's fake compose project:

- **Hot swap retries a failed migrate on every pass.** The old image keeps running, so each pass
  sees a digest that differs from the running one, pulls, runs the configurator and migrates
  again. Three passes gave three migrate attempts. Each attempt loads the database the old code
  is still serving.
- **How often that is depends on the timer.** `setup-timer --interval` takes any systemd time
  span, with no minimum. The default is 5 minutes. On a 15 second timer a failing migrate runs
  four times a minute, which is the flapping `ADR-025` set out to avoid.

A short interval is wanted, because it makes a deploy start soon after the tag moves. Without
back-off, the interval that suits deploying is also the rate at which a failure is retried.
Back-off separates the two.

On the recreate path a failed migrate leaves the new image running, so the next pass finds the
digest matching and the stack up and reports it converged. Back-off does not apply there, and
the migration is not retried at all (`W-054`).

## Decision

**Remember the failed digest, in `/run`.** When a pass fails to converge, cairn writes
`/run/cairn/failed-digest`: the digest, when it last failed, how many times, and the first
line of the error. `/run` is tmpfs, so a reboot clears it, as it clears the drained-workers
list. Nothing in it is a secret or a log line; it holds one entry and is overwritten.

**Wait before trying that digest again.** A pass whose desired digest is the remembered one
does nothing until 1 minute after the first failure, then 5, then 15, then 60 minutes after
each later one. While waiting, the pass reports *waiting*: the digest, the failure, how many
attempts, and when it will try again. It exits as a failure, so `systemctl is-failed` and
`doctor` keep showing that the environment is not where its tag says. Exiting 0 would hide an
unresolved failure. A waiting pass prints no reconcile result (`ADR-082`), because it does not
start to converge.

**Three things end the wait.**

- A different digest. Pushing a fix, or moving the tag back, is the operator's answer, and it
  goes ahead at once.
- A converged stack, however it got there.
- `cairn-adopt reconcile --retry-now`, for an operator who has fixed something outside the
  image (a locked table, a full disk) and wants to try now. `start` and `restart` are run by
  hand and retry at once too.

**An interrupt is not a failure.** Stopping a pass with Ctrl-C starts no back-off.

**A failed pull is not backed off** (Brian, 2026-12-25). Pulling an image does not load the
database, so it is not what the back-off protects, and a registry that is briefly down would
otherwise slow the deploy that follows it by up to an hour. A pass that fails before the image is
pulled is retried at the timer's interval. Failures after the pull (the configurator, the migrate,
starting the stack, health) back off.

## What it does not do

- **No rollback.** The old code keeps serving exactly as `ADR-025` leaves it.
- **No limit on attempts.** After 60 minutes it keeps trying hourly. Giving up entirely would
  need someone to notice; the failure exit code already asks for that.
- **No change to a pass that succeeds.** The state is cleared and nothing else differs.
- **No effect at the default interval for the first two waits.** With a 5 minute timer the next
  pass is already later than 1 or 5 minutes, so only the 15 and 60 minute waits delay anything.
- **No back-off if `/run/cairn` cannot be written.** Every read and write of the state is best
  effort, so a failure to write it means the digest is retried as before, never a failed pass.
  The timer runs as root by default, which can write it.
- **Not for the recreate path.** See `W-054`.

## Rejected alternatives

- **Place a hold after a failure.** A hold (`BR-DEPLOY-024`) stops every digest, including the
  fix. It is the operator's tool, and cairn placing one would be cairn deciding on its own.
- **Keep the state in `/var/lib`.** A reboot is a reasonable point to try again, and `/run`
  keeps cairn without durable state of its own (`ADR-026`).
- **A descriptor key for the schedule.** No target has asked for a different one yet.
- **Rely on a longer timer interval.** It slows every deploy to speed up nothing but the retry.

*(BR-DEPLOY-016, BR-DEPLOY-018, BR-DEPLOY-024, BR-DEPLOY-026, BR-DEPLOY-027)*
