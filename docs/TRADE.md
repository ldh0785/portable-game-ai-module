# Connecting inventory and trade

[한국어](TRADE_KO.md)

Your game plugin creates one Trading object per authenticated world and player. NPCs receive only functions that read prices and stock. The authority to settle a trade, and the ledger, stay in the game.

## 1. Run the example first

From the repository or the unpacked release ZIP:

```sh
python -m examples.trading.demo
```

It starts with a balance of 20 in a temporary SQLite file, buys one item at 7, sells it at 4 and ends at 17. The [example](../examples/trading/demo.py) assumes a capacity per item and unlimited shop funds. Do not create its tables in an existing game database.

## 2. Connect the game API

```python
from game_ai.trade import Trading
from game_ai.project import preview

def on_question(world_id, player_id, project, question, game_backend):
    session = Trading(world_id, player_id, game_backend)
    return preview(project, question, sources=session.sources("coin"))
```

`game_backend(world, player, request)` takes one request dictionary and returns one response dictionary. For a plugin in another language, implement it so the same JSON travels over an authenticated channel. The default web service exposes no route that writes trades. Work that is only possible on the game's main thread must be handed over by the plugin.

| Value | What your game supplies |
|---|---|
| world, player | Fixed ids authenticated by the server. Never trust names from chat or a request body. |
| npc, item | Map the pack's merchant and item codes to your shop and item ids. Use separate codes for different bound or upgraded states. |
| owned, balance | The quantity that can really be traded and the currency that can be spent, without locked slots or reserved money. |
| unit_price, revision | Computed by the game from level, reputation, discounts and tax. Change the quote revision when the terms change. |
| stock | Quantity the shop can sell. Keep "zero in stock" and "lookup failed" apart. |
| capacity | The game checks slots, weight, bundles and stack limits again when settling. |

Match the currency of `sources` with the price unit in the pack. Quotes in another currency, dated in the future or older than 60 seconds are not used in dialogue. Each lookup is independent and reserves neither price nor quantity.

## 3. game-ai-trade/1 requests and responses

Every request and response has `schema` set to `game-ai-trade/1`. A request may contain only `op` and the fields below. Ids and revisions are printable strings of 1 to 128 characters without leading or trailing spaces. Amounts and quantities are non-negative signed 64-bit integers; quantity is at least 1 and totals must fit the same range. Where JSON numbers are less precise, limit them to what your game can represent safely.

| op | Request fields | Normal response |
|---|---|---|
| inventory | item, currency | status=ok, item, currency, owned, balance |
| offer | npc, item, side | status=ok, npc, item, side, currency, unit_price, stock, revision, updated_at (Unix seconds) |
| commit | npc, item, side, order, quantity, unit_price, currency, revision | order, status=committed, total |
| receipt | order | the stored result, or order, status=unknown |

`side` is buy or sell from the player's point of view. Answer `unavailable` when a lookup is impossible, `rejected` with a `reason` for a definite refusal, and `conflict` when the same order id arrives with different contents. One order covers one item and one currency. Paying for several items at once, barter, auctions and trades between players are outside this version.

## 4. Settling and failures

1. Get a quote with `session.read` and show the item, quantity, unit price, currency and total in the game.
2. Issue a unique `order` only for an order confirmed in the game, then call `session.commit`. Never charge based on model output or a price sent by the client.
3. The game checks permission, distance, quote, balance, stock and capacity again, then settles payment, delivery, stock and receipt together in its ledger, or cancels them together. If this cannot be atomic, you need a reservation and recovery procedure of your own.
4. Store the outcome, committed or rejected, per world, player and order id. If a response is lost or fails validation, check with `receipt`. `unknown` means it is unclear whether it was processed: do not refund or create a new order, retry only with the same contents and the same id. If a changed quote caused the rejection, ask for confirmation again and use a new id.

The SQLite example does this inside one file. Using that file alongside another game's ledger does not make the two atomic. In a real game, replace it with an adapter for that game's trade API.
