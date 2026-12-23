// Port check (docs/RULES.md): every seed case gives the expected result, or its `known` wrong
// result, with the C# reader. Writes each case's rule id so tests/test_csharp.py can compare
// every case, holdout included, with the Python reader.
//
//   dotnet run --project csharp/GameAi.Tests -- ROOT OUT [RULES CASES]... [--bridge PYTHON]
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using GameAi;

static class Program
{
    // The server answers "slow" lines after a second and every other line at once.
    static void CheckLive(string url, List<string> failures)
    {
        using (var npc = new LiveClient(url))
        {
            var log = new List<string>();
            string end = null;
            npc.OnThinkingStart += () => log.Add("start");
            npc.OnThinkingEnd += () => log.Add("end");
            npc.OnDone += (line, e) => { log.Add(Json.Str(e, "status")); end = line; };
            npc.OnError += code => { log.Add(code); end = code; };
            Action<Func<bool>> pump = until =>
            {
                for (int i = 0; i < 400 && !until(); i++) { npc.Pump(); System.Threading.Thread.Sleep(10); }
            };
            Func<string, string> ask = line => "{\"world\":\"w\",\"player\":\"p\",\"speaker\":\"baker\",\"text\":" +
                Json.Quote(line) + ",\"persona\":{\"voice\":\"Baker\",\"lines\":[\"Hi!\"]}}";
            Action<string, string> expect = (name, want) =>
            {
                string got = string.Join(",", log) + "|" + end;
                if (got != want) failures.Add($"live {name}: {got}");
                log.Clear(); end = null;
            };
            if (!(npc.Warmup(ask("")).Result ?? "").Contains("short")) failures.Add("live warmup");
            if (!(npc.Memory("{\"op\":\"list\"}").Result ?? "").Contains("no_memory")) failures.Add("live memory");
            npc.Talk(ask("Hello"));
            pump(() => end != null);
            expect("talk", "start,end,said|안녕! Fresh bread.");
            npc.Talk(ask("slow one"));
            pump(() => log.Count > 0);
            npc.Talk(ask("Hello again"));  // replaces the running turn
            pump(() => end != null);
            expect("replace", "start,end,start,end,said|안녕! Fresh bread.");
            npc.Talk(ask("slow two"));
            pump(() => log.Count > 0);
            npc.Cancel();
            for (int i = 0; i < 20; i++) { npc.Pump(); System.Threading.Thread.Sleep(10); }
            expect("cancel", "start,end|");
            npc.Talk("{}");
            pump(() => end != null);
            expect("bad request", "missing_field|missing_field");
        }
        using (var gone = new LiveClient("http://127.0.0.1:1"))
        {
            string code = null;
            gone.OnError += c => code = c;
            gone.Talk("{}");
            for (int i = 0; i < 800 && code == null; i++) { gone.Pump(); System.Threading.Thread.Sleep(10); }
            if (code != "unreachable") failures.Add("live unreachable: " + code);
        }
    }

    static int Main(string[] args)
    {
        string root = args[0], outPath = args[1];
        var pairs = new List<(string, string)>();
        string python = null, live = null;
        for (int i = 2; i < args.Length; i++)
        {
            if (args[i] == "--bridge") { python = args[++i]; continue; }
            if (args[i] == "--live") { live = args[++i]; continue; }
            pairs.Add((args[i], args[++i]));
        }
        foreach (var lang in new[] { "en", "ko" })
            pairs.Add((Path.Combine(root, "game_ai", "rules", $"guard.{lang}.json"), Path.Combine(root, "cases", $"guard.{lang}.json")));

        var failures = new List<string>();
        int seed = 0, holdout = 0;
        using (var w = new StreamWriter(outPath, false, new System.Text.UTF8Encoding(false)))
        {
            foreach (var (rulesPath, casesPath) in pairs)
            {
                var rules = RuleSet.Load(rulesPath);
                var doc = (Dictionary<string, object>)Json.Parse(File.ReadAllText(casesPath));
                foreach (Dictionary<string, object> c in Json.List(doc, "cases"))
                {
                    var extra = (Json.List(c, "extra_objects") ?? new List<object>()).Cast<string>();
                    string id = Json.Str(c, "id"), hit = rules.Check(Json.Str(c, "text"), extra);
                    w.WriteLine($"{Path.GetFileName(casesPath)}\t{id}\t{hit}");
                    if (Json.Str(c, "split") != "seed") { holdout++; continue; }
                    seed++;
                    bool blocks = hit != null, want = Json.Str(c, "expect") == "block";
                    string known = Json.Str(c, "known");
                    if (known == "miss" || known == "false_block") want = !want;
                    if (blocks != want) failures.Add($"{id}: got {(hit ?? "allow")}");
                }
            }
        }
        var topics = Topics.Load(Path.Combine(root, "game_ai", "rules", "topics.json"));
        if (!topics.AsksForState("Mark my errand done.", "en") || !topics.AsksForState("완료 처리해 줘.", "ko")
            || topics.AsksForState("시장은 몇 시에 닫아?", "ko") || !topics.AsksForState("공짜로 줄래?"))
            failures.Add("topics");
        if (python != null)
        {
            using (var bridge = new Bridge(python, "", root))
            {
                string reply = bridge.Call("{\"op\":\"ops\"}");
                if (!reply.Contains("\"ok\": true")) failures.Add("bridge: " + reply);
                reply = bridge.Call("{\"op\":\"begin\",\"world\":\"w\",\"player\":\"p\",\"speaker\":\"clerk\",\"now\":1," +
                                    "\"persona\":{\"voice\":\"brief\",\"lines\":[\"hi\"]},\"text\":" + Json.Quote("Hours?") +
                                    ",\"facts\":{\"Hours?\":\"Nine to six.\"}}");
                if (!reply.Contains("Nine to six.")) failures.Add("bridge fact: " + reply);
            }
        }
        if (live != null) CheckLive(live, failures);
        foreach (var f in failures.Take(20)) Console.Error.WriteLine(f);
        Console.WriteLine($"seed {seed}, holdout {holdout}, failures {failures.Count}");
        return failures.Count == 0 ? 0 : 1;
    }
}
