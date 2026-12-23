"""Two-phase game adapter. Never run model I/O in an authoritative game tick."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore
from typing import Protocol, Sequence

from .policy import Actor, Offer, Option, candidates


class GamePort(Protocol):
    def observe(self, world: str, actor: str) -> tuple[Actor, Sequence[Option]]: ...
    def apply_if_current(
        self, world: str, actor: str, revision: int, op: Option
    ) -> bool:
        """Atomically check revision, ownership, resources and target, execute, then bump revision."""
        ...


class Brain:
    def __init__(self, game: GamePort, *, ttl=3, **limits):
        if ttl <= 0:
            raise ValueError("ttl must be positive")
        self.game, self.ttl, self.limits = game, ttl, limits

    def plan(self, world, actor, now):
        state, options = self.game.observe(world, actor)
        if (world, actor) != (state.world, state.id):
            raise ValueError("adapter returned a different actor")
        return Offer(
            world,
            actor,
            state.revision,
            now + self.ttl,
            candidates(state, options, now, **self.limits),
        )

    def commit(self, offer, now, choice=None):
        """Pass the original server-side Offer. Only choice may come from the model."""
        if not offer.choices or now >= offer.deadline:
            return False
        op = (
            offer.choices[0]
            if choice is None
            else next((x for x in offer.choices if x.id == choice), None)
        )
        if not op:
            return False
        current = self.plan(offer.world, offer.actor, now)
        if current.revision != offer.revision or op not in current.choices:
            return False
        return self.game.apply_if_current(offer.world, offer.actor, offer.revision, op)


class Workers:
    """Bounded optional inference. Poll on a later tick, never wait for the model."""

    def __init__(self, size=1):
        self._slots = BoundedSemaphore(size)
        self._pool = ThreadPoolExecutor(max_workers=size)

    def submit(self, fn, *args):
        if not self._slots.acquire(blocking=False):
            return None
        try:
            future = self._pool.submit(fn, *args)
        except BaseException:
            self._slots.release()
            raise
        future.add_done_callback(lambda _: self._slots.release())
        return future

    def close(self):
        self._pool.shutdown(wait=True, cancel_futures=True)


def poll(future, now, deadline, fallback):
    """Returns (finished, value). Once finished, discard the handle even on timeout."""
    if future is None or now >= deadline:
        return True, fallback
    if not future.done():
        return False, None
    try:
        return True, future.result()
    except Exception:
        return True, fallback
