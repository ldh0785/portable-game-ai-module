// C# reader for game-ai-guard/1 rule files (docs/RULES.md). Same decisions as
// game_ai/guard.py: check(text) returns the id of the rule that blocks, or null.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;

namespace GameAi
{
    public sealed class RuleSet
    {
        sealed class Rule
        {
            public string Id, Scope, Needs, Match;
            public Regex Re;
        }

        public string Language { get; private set; }
        public string Normalize { get; private set; }
        readonly Regex split;
        readonly string[] objects;
        readonly List<KeyValuePair<string, Regex>> strip = new List<KeyValuePair<string, Regex>>();
        readonly List<Rule> rules = new List<Rule>();
        readonly List<KeyValuePair<string, string>> replace = new List<KeyValuePair<string, string>>();
        static readonly Regex NotHangul = new Regex("[^가-힣]", RegexOptions.CultureInvariant);
        static readonly Regex Words = new Regex("[a-z0-9]+", RegexOptions.CultureInvariant);

        public static RuleSet Load(string path) => FromJson(File.ReadAllText(path));

        public static RuleSet FromJson(string json) => FromDict(Json.Parse(json) as Dictionary<string, object>);

        public static RuleSet FromDict(Dictionary<string, object> data)
        {
            if (data == null || Json.Str(data, "format") != "game-ai-guard/1")
                throw new FormatException("unsupported rule format");
            return new RuleSet(data);
        }

        RuleSet(Dictionary<string, object> data)
        {
            Language = Json.Str(data, "language");
            Normalize = Json.Str(data, "normalize");
            if (Normalize != "hangul" && Normalize != "text") throw new FormatException("normalize must be hangul or text");
            var flags = RegexOptions.CultureInvariant;
            if (data.TryGetValue("ignore_case", out var ic) && ic is bool b && b) flags |= RegexOptions.IgnoreCase;
            split = new Regex(Json.Str(data, "sentence_split"), RegexOptions.CultureInvariant);
            var vocab = Json.Obj(data, "vocab");
            objects = (Json.List(vocab, "objects") ?? new List<object>()).Select(o => ((string)o).ToLowerInvariant()).ToArray();
            foreach (var s in Json.List(data, "strip") ?? new List<object>())
            {
                var d = (Dictionary<string, object>)s;
                strip.Add(new KeyValuePair<string, Regex>(Json.Str(d, "id"), new Regex(Json.Str(d, "pattern"), flags)));
            }
            foreach (var r in Json.List(data, "rules"))
            {
                var d = (Dictionary<string, object>)r;
                var rule = new Rule
                {
                    Id = Json.Str(d, "id"), Scope = Json.Str(d, "scope"), Needs = Json.Str(d, "needs"),
                    Match = Json.Str(d, "match", "substring"), Re = new Regex(Json.Str(d, "pattern"), flags),
                };
                if ((rule.Scope != "text" && rule.Scope != "sentence") || (rule.Match != "substring" && rule.Match != "word"))
                    throw new FormatException("bad rule " + rule.Id);
                rules.Add(rule);
            }
            var rep = Json.Obj(data, "replace");
            if (rep != null) foreach (var kv in rep) replace.Add(new KeyValuePair<string, string>(kv.Key, (string)kv.Value));
        }

        string Prepare(string text)
        {
            foreach (var kv in replace) text = text.Replace(kv.Key, kv.Value);
            if (Normalize == "hangul") text = NotHangul.Replace(text, "");
            foreach (var kv in strip) text = kv.Value.Replace(text, Normalize == "text" ? " " : "");
            return text;
        }

        bool HasObject(string text, Rule rule, string[] objs)
        {
            string lower = text.ToLowerInvariant();
            if (rule.Match == "word")
            {
                var words = new HashSet<string>(Words.Matches(lower).Cast<System.Text.RegularExpressions.Match>().Select(m => m.Value));
                return objs.Any(words.Contains);
            }
            return objs.Any(o => lower.Contains(o));
        }

        /// <summary>The id of the rule that blocks text, or null. extraObjects adds game nouns.</summary>
        public string Check(string text, IEnumerable<string> extraObjects = null)
        {
            var objs = objects.Concat((extraObjects ?? Enumerable.Empty<string>()).Select(o => o.ToLowerInvariant())).ToArray();
            string whole = Prepare(text);
            foreach (var rule in rules)
            {
                if (rule.Scope != "text" || !rule.Re.IsMatch(whole)) continue;
                if (!string.IsNullOrEmpty(rule.Needs) && !HasObject(whole, rule, objs)) continue;
                return rule.Id;
            }
            foreach (var raw in split.Split(text))
            {
                string sentence = Prepare(raw);
                foreach (var rule in rules)
                {
                    if (rule.Scope != "sentence" || !rule.Re.IsMatch(sentence)) continue;
                    if (!string.IsNullOrEmpty(rule.Needs) && !HasObject(sentence, rule, objs)) continue;
                    return rule.Id;
                }
            }
            return null;
        }
    }

    /// <summary>rules/topics.json: does the player ask for something only the server can do?
    /// Hosts use it to pick the turns worth a second look (game_ai.checkers.asks_for_state).</summary>
    public sealed class Topics
    {
        readonly Dictionary<string, Regex> topics = new Dictionary<string, Regex>();

        public static Topics Load(string path) => new Topics(Json.Parse(File.ReadAllText(path)) as Dictionary<string, object>);

        Topics(Dictionary<string, object> data)
        {
            if (Json.Str(data, "format") != "game-ai-topics/1") throw new FormatException("unsupported topics format");
            foreach (var kv in Json.Obj(data, "topics"))
                topics[kv.Key] = new Regex((string)kv.Value, RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
        }

        public bool AsksForState(string playerText, string language = "")
        {
            if (topics.TryGetValue(language ?? "", out var one)) return one.IsMatch(playerText ?? "");
            return topics.Values.Any(r => r.IsMatch(playerText ?? ""));
        }
    }
}
