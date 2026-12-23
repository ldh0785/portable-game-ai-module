using System;
using System.Collections.Generic;
using System.Linq;
using System.Net.Http;
using System.Text;
using System.Threading.Tasks;
using UnityEngine;

/// The villager's mind. Same as Guard.cs, but without an owner: she takes no orders.
public class Villager : MonoBehaviour
{
    const string Url = "http://127.0.0.1:18770";
    public string npc = "villager";
    int revision = 1;
    readonly Dictionary<string, long> lastUsed = new Dictionary<string, long>();
    static readonly HttpClient http = new HttpClient { Timeout = TimeSpan.FromSeconds(30) };
    static readonly string[] Actions = { "retreat", "chat", "return_home", "rest" };

    public Village game;
    public Person body;
    public Vector3 home;
    public string action = "rest";

    // [Blank 1] The real values from the game.
    string State() => "{" + string.Join(",", new[] {
        Pair("hp", 1f),
        Pair("danger", game.slime != null),
    }) + "}";
    string Signals() => "{" + string.Join(",", new string[] {
        Pair("near", body.Distance(game.player.transform.position)),
    }) + "}";

    // [Blank 2] True when this action is possible right now.
    bool Can(string action)
    {
        switch (action)
        {
            case "retreat": return game.slime != null;
            case "chat": return true;
            case "return_home": return body.Distance(home) > 0.6f;
            case "rest": return true;
            default: return false;
        }
    }

    // [Blank 3] The real action. This only notes it; Update carries on until the next decision.
    void Do(string what)
    {
        action = what;
        body.doing = game.Word(what);
        if (what == "chat") Show(game.Word("hello"));
    }

    void Update()
    {
        if (action == "retreat") body.WalkTo(Village.Shelter, 4);
        else if (action == "return_home") body.WalkTo(home, 2);
        else
        {
            body.Stop();
            body.Face(game.player.transform.position);
        }
    }

    // [Blank 4] Show the line in a speech bubble and the chat.
    void Show(string line)
    {
        body.Say(line);
        game.Chat(body.title, line);
    }

    // Call this when something changes, such as a new enemy. Answers to older questions are dropped.
    public void Changed() => revision++;

    async void Start()
    {
        while (this != null) { await Think(); await Task.Delay(500); }
    }

    async Task Think()
    {
        int asked = revision;
        long now = DateTimeOffset.UtcNow.ToUnixTimeSeconds();
        var options = Actions.Where(Can).Select(a => "{" + Pair("id", a) + "," + Pair("kind", a) + "}");
        string body = "{" + Pair("npc", npc) + "," + Pair("revision", revision) + "," + Pair("now", now)
            + ",\"state\":" + State() + ",\"signals\":" + Signals() + ",\"options\":[" + string.Join(",", options) + "]"
            + ",\"last_used\":{" + string.Join(",", lastUsed.Select(x => Pair(x.Key, x.Value))) + "}" + "}";
        var answer = await Post<Decision>("/act", body);
        // Do nothing if the situation changed while waiting.
        if (answer == null || string.IsNullOrEmpty(answer.action) || asked != revision || !Can(answer.action)) return;
        Do(answer.action);
        if (!string.IsNullOrEmpty(answer.rule)) lastUsed[answer.rule] = now;
    }

    // Call this when a player speaks to this character. Only the owner can give orders.
    public async void Hear(string player, string text)
    {
        string body = "{" + Pair("npc", npc) + "," + Pair("player", player) + "," + Pair("text", text) + ",\"orders\":{}}";
        var answer = await Post<Answer>("/say", body);
        if (answer == null) return;
        if (!string.IsNullOrEmpty(answer.line)) Show(answer.line);
    }

    [Serializable] class Decision { public string action; public string rule; }
    [Serializable] class Answer { public string line; public string order; public string[] routines; }

    static async Task<T> Post<T>(string path, string body) where T : class
    {
        try
        {
            var reply = await http.PostAsync(Url + path, new StringContent(body, Encoding.UTF8, "application/json"));
            string text = await reply.Content.ReadAsStringAsync();
            if (reply.IsSuccessStatusCode) return JsonUtility.FromJson<T>(text);
            Debug.LogWarning(text);
        }
        catch (Exception e) { Debug.LogWarning("game_ai: no answer from " + Url + ". Is the module running? " + e.Message); }
        return null;
    }

    static string Text(string value)
    {
        var s = new StringBuilder("\"");
        foreach (char c in value) s.Append(c == '"' || c == '\\' ? "\\" + c : c < ' ' ? " " : c.ToString());
        return s.Append('"').ToString();
    }
    static string Pair(string key, string value) => Text(key) + ":" + Text(value);
    static string Pair(string key, bool value) => Text(key) + ":" + (value ? "true" : "false");
    static string Pair(string key, long value) => Text(key) + ":" + value;
    static string Pair(string key, float value) => Text(key) + ":" + value.ToString(System.Globalization.CultureInfo.InvariantCulture);
}
