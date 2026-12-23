# GameAi for C# / .NET / Unity

The rule reader and the bridge client, for hosts written in C#. The library targets
`netstandard2.1` and has no package dependencies, so it drops into Unity or any .NET host.

| File | What |
|---|---|
| `GameAi/RuleSet.cs` | reads `game-ai-guard/1` rule files (`game_ai/rules/guard.*.json`, or the merged guard `game_ai.convert` writes) and returns the same rule id as `game_ai.guard` |
| `GameAi/RuleSet.cs` `Topics` | reads `game_ai/rules/topics.json`: does the player ask for items, money, rewards, a move or a quest change? |
| `GameAi/Bridge.cs` | starts `python -m game_ai.bridge` (with `--pack name=folder` if you like) and sends one JSON line per request |
| `GameAi/LiveClient.cs` | talks to `game_ai.web` over HTTP: `OnThinkingStart`, `OnThinkingEnd`, `OnDone`, `OnError`, `Cancel`, `Warmup` and `Memory` |
| `GameAi/Json.cs` | a small JSON reader for the rule files, and `Json.Quote` for building requests |

```csharp
var rules = RuleSet.Load("build/ko/guard.ko.json");    // the converter's merged guard
string blocked = rules.Check(modelAnswer);               // rule id, or null to show the line

using var bridge = new Bridge("python", "--pack town=build/ko");
string reply = bridge.Call("{\"op\":\"begin\",\"pack\":\"town\",\"world\":\"w\",\"player\":\"p1\"," +
                           "\"speaker\":\"brannoc\",\"now\":1,\"text\":" + Json.Quote(playerText) + "}");
```

Dialogue state, prompts and the model call stay in the Python service; C# hosts either call it
through `Bridge` (or the HTTP server `game_ai.web`) or check answers locally with `RuleSet`.

**Thinking motion and warm-up.** Start `python -m game_ai.web` with a model, then in Unity:

```csharp
public class NpcTalk : MonoBehaviour
{
    [SerializeField] Animator animator;
    [SerializeField] TMPro.TMP_Text bubble;
    LiveClient npc;

    void Awake()
    {
        npc = new LiveClient("http://127.0.0.1:8766");
        npc.OnThinkingStart += () => { animator.SetBool("Thinking", true); bubble.text = "..."; };
        npc.OnThinkingEnd += () => { animator.SetBool("Thinking", false); bubble.text = ""; };
        npc.OnDone += (line, data) => bubble.text = line ?? "";
        npc.OnError += code => Debug.LogWarning("NPC: " + code);
    }

    void Update() => npc.Pump();                     // events are raised here, on the main thread
    void OnDestroy() => npc.Dispose();
    void OnTriggerEnter(Collider other) { _ = npc.Warmup(Request("")); }
    public void Say(string text) => npc.Talk(Request(text));

    string Request(string text) =>
        "{\"pack\":\"town\",\"world\":\"w\",\"player\":\"p1\",\"speaker\":\"brannoc\",\"text\":" + Json.Quote(text) + "}";
}
```

`LiveClient` is tested on .NET against the real server. The component above has not been run inside
the Unity editor.

**Port check.** `csharp/GameAi.Tests` runs every seed case in `cases/` (it must give the expected
result or its `known` wrong result) and writes the rule id of every case. `tests/test_csharp.py`
(`GAME_AI_DOTNET=1`) compares them with the Python reader: on 2026-12-17 all 1,946 cases, holdout
and converter-generated cases included, gave the same rule id.

```sh
dotnet run --project csharp/GameAi.Tests -c Release -- . out.txt --bridge python
```

C# 판은 규칙 검사기(RuleSet), 요청 주제 판별(Topics), Python 서비스 연결(Bridge)만 옮겼습니다.
대화 상태·프롬프트·모델 호출은 Python 서비스에 두고, Unity·.NET 서버는 Bridge 나 HTTP 로 부르거나
RuleSet 으로 답만 직접 검사합니다. 모든 사례 1,946개에서 Python 판과 같은 규칙 id 가 나왔습니다.
