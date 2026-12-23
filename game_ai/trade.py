"""Game-owned trading. Bind identity in a trusted plugin, never in chat."""
from dataclasses import dataclass
from typing import Callable
import time

SCHEMA = "game-ai-trade/1"
LIMIT = 2**63 - 1
_OFFER = {"npc", "item", "side"}
_FIELDS = {
    "inventory": {"item", "currency"},
    "offer": _OFFER,
    "receipt": {"order"},
    "commit": _OFFER | {"order", "quantity", "currency", "unit_price", "revision"},
}


def _id(value):
    if not isinstance(value, str) or not value.isprintable() or not 1 <= len(value.strip()) <= 128 or value != value.strip():
        raise ValueError("invalid trade identifier")
    return value


def _amount(value, minimum=0):
    if type(value) is not int or not minimum <= value <= LIMIT:
        raise ValueError("invalid trade amount")
    return value


def validate(request):
    if not isinstance(request, dict) or request.get("schema") != SCHEMA:
        raise ValueError("expected " + SCHEMA)
    op = _id(request.get("op"))
    if op not in _FIELDS or set(request) != _FIELDS[op] | {"schema", "op"}:
        raise ValueError("unexpected trade fields")
    for key in _FIELDS[op]:
        if key in ("quantity", "unit_price"):
            _amount(request[key], int(key == "quantity"))
        else:
            _id(request[key])
    if "side" in request and request["side"] not in ("buy", "sell"):
        raise ValueError("invalid side")
    if op == "commit":
        _amount(request["quantity"] * request["unit_price"])
    return dict(request)


@dataclass(frozen=True)
class Trading:
    """One authenticated session. backend(world, player, request) runs in the game."""
    world: str
    player: str
    backend: Callable[[str, str, dict], dict]

    def __post_init__(self):
        _id(self.world)
        _id(self.player)

    def read(self, request):
        data = validate(request)
        if data["op"] == "commit":
            raise ValueError("writes require a confirmed game action")
        return self._call(data)

    def commit(self, request):
        """Call only after the game authorizes and confirms the exact order."""
        data = validate(request)
        if data["op"] != "commit":
            raise ValueError("expected commit")
        return self._call(data)

    def _call(self, data):
        result = self.backend(self.world, self.player, dict(data))
        op = data["op"]
        if not isinstance(result, dict) or result.get("schema") != SCHEMA:
            raise ValueError("invalid trade response")
        status = result.get("status")
        if op in ("receipt", "commit"):
            if result.get("order") != data["order"]:
                raise ValueError("wrong order")
            if status == "committed":
                _amount(result.get("total"))
                if op == "commit" and result["total"] != data["quantity"] * data["unit_price"]:
                    raise ValueError("wrong total")
            elif status not in ("rejected", "unknown", "conflict"):
                raise ValueError("invalid order state")
        elif status == "ok":
            for key in _FIELDS[op]:
                if result.get(key) != data[key]:
                    raise ValueError("wrong offer or inventory")
            if op == "offer":
                _id(result.get("currency"))
                _id(result.get("revision"))
                for key in ("unit_price", "stock", "updated_at"):
                    _amount(result.get(key))
            else:
                for key in ("owned", "balance"):
                    _amount(result.get(key))
        elif status != "unavailable":
            raise ValueError("invalid read state")
        return result

    def sources(self, currency):
        """Read-only market callbacks. Prices are in the configured currency."""
        _id(currency)

        def offer(npc, item):
            try:
                row = self.read(dict(schema=SCHEMA, op="offer", npc=npc, item=item, side="buy"))
                if (row["status"] == "ok" and row["currency"] == currency
                        and 0 <= int(time.time()) - row["updated_at"] <= 60):
                    return row
            except (OSError, ValueError):
                pass
            return {}

        def inventory(npc, item):
            row = offer(npc, item)
            return row.get("updated_at"), row.get("stock")

        return {"quote": lambda npc, item, level: offer(npc, item).get("unit_price"),
                "inventory": inventory}

