# Tuning models and evaluating classifiers for your game

[한국어](TUNING_KO.md)

## Default behaviour

Dialogue uses instructions per role and facts confirmed by the game. Storing memories is separate from training a model. This project contains no pretrained weights, personal data or real chat logs, and it does not learn while people play.

- [ChatModel](../game_ai/model.py) calls an OpenAI-compatible Chat Completions server or the Claude Messages API. Defaults: 224 output tokens, temperature 0.32, top_p 0.80, a 15-second HTTP limit and responses up to 64 KiB. Set temperature or top_p to `None` to use the server's default (the Claude format sends neither). `<think>` sections are removed, and `no_think=True` asks a local server to skip thinking. Models that think by default, like Gemma 4, otherwise spend all their tokens thinking and return nothing; the error then says so. Real output is in the [persona example](../examples/personas/README.md#english). Choose values that suit your model server.
- [Director](../game_ai/director.py) uses separate workers for dialogue and choosing actions. Without a model it uses the server's options and prepared lines. Set `decisions=True` to let a model choose actions.
- [Dialogue](../game_ai/speech.py) keeps the last six exchanges in memory for 30 minutes. Summaries to store are supplied by a trusted server. Keep public notices and private journals apart, and test that one user's information never reaches another.
- With little data, start by writing down allowed intents and aliases. To fine-tune a model, build a training set from data you have the right to use, and keep validation and final test sets separate. Record the model version, preprocessing, random seed, learning rate, epochs, threshold and latency. Run the final test only after choosing the model.

## Deciding whether a classifier is worth adopting

1. Define the game's intents and `unknown` first. Separate data by similar sentences and by writing session, so rewordings of one line never appear in both training and validation. Use only synthetic examples you can publish or material you have permission for.
2. Record predictions from a rules-only baseline and from the candidate model on the same questions. The evaluator below needs only split, gold, baseline, candidate, allowed and confidence, not the actual sentences. Calibrate confidence on validation data.
3. Use the candidate only when the baseline says `unknown` and the prediction passes the allow list and the threshold. Count separately how often a correct "unknown" became a wrong answer. Before adopting it, also check latency, factual errors in final answers and memory leaks between users.

```sh
python -m game_ai.evaluate game_ai/sample.jsonl 0.7
python -m game_ai.evaluate game_ai/sample.jsonl 0.8
```

The [sample](../game_ai/sample.jsonl) is four synthetic rows that show how it works. At 0.7, one correct "unknown" in the new-phrasing set turns into a wrong answer; at 0.8 it is kept. The tool compares predictions. It includes no trainer and no earlier model weights.
