"""Nonblocking orchestration. Run begin/finish on a single adapter thread."""

from dataclasses import dataclass

from .engine import Workers, poll
from .systems import Audit


@dataclass
class Job:
    request: object
    result: object
    deadline: int
    done: bool = False


class Director:
    """Separate dialogue and optional decision capacity. Rule-only by default."""

    def __init__(self, brain, chat, model=None, *, decisions=False, decision_gap=5):
        self.brain, self.chat, self.model = brain, chat, model
        self.decisions, self.gap = decisions, decision_gap
        self.speech, self.plans = Workers(), Workers()
        self.next_decision = 0
        self.audit = Audit()

    def begin_action(self, world, actor, now):
        offer = self.brain.plan(world, actor, now)
        future = None
        if (
            self.model
            and self.decisions
            and now >= self.next_decision
            and len(offer.choices) > 1
        ):
            future = self.plans.submit(self.model.choose, offer)
            if future is not None:
                self.next_decision = now + self.gap
        # Leave time to recheck and apply the rule choice before offer expiry.
        return Job(offer, future, offer.deadline - 1)

    def finish_action(self, job, now):
        if job.done:
            return False
        ready, choice = poll(job.result, now, job.deadline, None)
        if not ready:
            return None
        job.done = True
        if job.result is not None and choice is None:
            self.audit.record("fallback")
        applied = self.brain.commit(job.request, now, choice)
        self.audit.record("accepted" if applied else "stale")
        return applied

    def begin_reply(self, world, player, persona, zone, text, now, **kwargs):
        turn = self.chat.begin(world, player, persona, zone, text, now, **kwargs)
        if turn is None:
            return None
        future = None
        if self.model and not turn.direct:
            future = self.speech.submit(self.model.complete, turn.messages)
        return Job(turn, future, turn.expires)

    def finish_reply(self, job, now, *, allow=None):
        """(ready, text). A final None means the conversation was cancelled or replaced."""
        if job is None or job.done:
            return True, None
        ready, line = poll(job.result, now, job.deadline, None)
        if not ready:
            return False, None
        job.done = True
        offline = self.model is None and not job.request.direct
        text = self.chat.finish(job.request, line, now, allow=allow, offline=offline)
        self.audit.record(
            "stale"
            if text is None
            else "offline"
            if offline
            else "fallback"
            if text == job.request.fallback
            else "accepted"
        )
        return True, text

    def close(self):
        self.speech.close()
        self.plans.close()
