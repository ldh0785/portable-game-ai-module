using System;
using System.Collections.Generic;
using System.Linq;
using System.Net.Http;
using System.Text;
using System.Threading.Tasks;
using UnityEngine;

/// The guard's mind. Portable AI Studio wrote this code ("Connect to your game", Unity); the parts
/// marked [Blank 1] to [Blank 4] are filled in for this game.
public class Guard : MonoBehaviour
{
    const string Url = "http://127.0.0.1:18770";
    public string npc = "guard";
    public string owner = "player1";
    public string command = "";
    public string[] routines = new string[0];
    int revision = 1;
    readonly Dictionary<string, long> lastUsed = new Dictionary<string, long>();
    static readonly HttpClient http = new HttpClient { Timeout = TimeSpan.FromSeconds(30) };
    static readonly string[] Actions = { "recover", "fight", "follow", "store", "rest", "farm" };

    const int Basket = 5;   // how many apples it holds
    public Village game;
    public Person body;
    public float hp = 100;
    public int apples;
    public string action = "rest";
    public event Action<Decision, bool> Decided;   // for the panel on the right
    int potions = 1, left;   // left: apples to pick for one order
    float work;

    // [Blank 1] The real values from the game.
    string State() => "{" + string.Join(",", new[] {
        Pair("hp", hp / 100),
        Pair("danger", false),
        Pair("distance", PlayerDistance),
        Pair("owner", owner), Pair("issuer", owner), Pair("command", command),
    }) + "}";
    string Signals() => "{" + string.Join(",", new string[] {
        Pair("enemy", game.slime != null),
        Pair("basket", apples),
    }) + "}";
    public float PlayerDistance => body.Distance(game.player.transform.position);

    // [Blank 2] True when this action is possible right now.
    public bool Can(string action)
    {
        switch (action)
        {
            case "recover": return potions > 0 && hp < 100;
            case "fight": return game.slime != null;
            case "follow": return PlayerDistance > 2.5f || command == "follow";
            case "store": return apples > 0;
            case "rest": return true;
            case "farm": return apples < Basket;
            default: return false;
        }
    }

    // [Blank 3] The real action. This only notes it; Update carries on until the next decision.
    void Do(string what)
    {
        if (what != action) work = 0;
        action = what;
        body.doing = game.Word(what);
    }

    void Update()
    {
        body.working = false;
        switch (action)
        {
            case "rest":
                body.Stop();
                body.Face(game.player.transform.position);
                break;
            case "follow":
                body.WalkTo(game.player.transform.position, 3.6f, 2);
                break;
            case "fight":
                if (game.slime == null || !body.WalkTo(game.slime.transform.position, 3.6f, 1.4f)) break;
                body.Face(game.slime.transform.position);
                body.working = true;
                game.slime.Hurt(20 * Time.deltaTime);
                break;
            case "recover":
                body.Stop();
                if (!Can("recover") || !Works(1)) break;
                potions--;
                hp = Mathf.Min(100, hp + 70);
                Changed();
                break;
            case "farm":
                if (!Can("farm") || !body.WalkTo(Village.Tree, 3, 1.2f)) break;
                body.working = true;
                if (!Works(1)) break;
                apples++;
                left--;
                if (command == "farm" && left <= 0) Finished();
                Changed();
                break;
            case "store":
                if (!body.WalkTo(Village.Chest, 3, 1.2f) || apples == 0) break;
                game.stored += apples;
                apples = 0;
                if (command == "store") Finished();
                Changed();
                break;
        }
    }

    bool Works(float seconds)
    {
        work += Time.deltaTime;
        if (work < seconds) return false;
        work = 0;
        return true;
    }

    public void Hit(float damage)
    {
        float before = hp;
        hp = Mathf.Max(1, hp - damage);
        if (before > 30 && hp <= 30) Changed();
    }

    // [Blank 4] Show the line in a speech bubble and the chat.
    void Show(string line)
    {
        body.Say(line);
        game.Chat(body.title, line);
    }

    // Call this when something changes, such as a new enemy. Answers to older questions are dropped.
    public void Changed() => revision++;

    // Call this when an order is finished.
    public void Finished() { command = ""; Changed(); }

    async void Start()
    {
        Hear(owner, "");   // loads what was kept before
        while (this != null) { await Think(); await Task.Delay(500); }
    }

    async Task Think()
    {
        int asked = revision;
        long now = DateTimeOffset.UtcNow.ToUnixTimeSeconds();
        var options = Actions.Where(Can).Select(a => "{" + Pair("id", a) + "," + Pair("kind", a) + (a == "follow" ? "," + Pair("target", owner) : "") + "}");
        string body = "{" + Pair("npc", npc) + "," + Pair("revision", revision) + "," + Pair("now", now)
            + ",\"state\":" + State() + ",\"signals\":" + Signals() + ",\"options\":[" + string.Join(",", options) + "]"
            + ",\"last_used\":{" + string.Join(",", lastUsed.Select(x => Pair(x.Key, x.Value))) + "}"
            + ",\"routines\":[" + string.Join(",", routines.Select(Text)) + "]" + "}";
        var answer = await Post<Decision>("/act", body);
        // Do nothing if the situation changed while waiting.
        if (answer == null || string.IsNullOrEmpty(answer.action) || asked != revision || !Can(answer.action))
        {
            if (answer != null) Decided?.Invoke(answer, false);
            return;
        }
        Do(answer.action);
        Decided?.Invoke(answer, true);
        if (!string.IsNullOrEmpty(answer.rule)) lastUsed[answer.rule] = now;
    }

    // Call this when a player speaks to this character. Only the owner can give orders.
    public async void Hear(string player, string text)
    {
        bool mine = player == owner;
        string body = "{" + Pair("npc", npc) + "," + Pair("player", player) + "," + Pair("text", text)
            + ",\"orders\":" + (mine ? Orders : "{}") + (mine ? ",\"routines\":" + Routines : "") + "}";
        var answer = await Post<Answer>("/say", body);
        if (answer == null) return;
        if (!string.IsNullOrEmpty(answer.line)) Show(answer.line);
        if (!mine) return;
        string[] before = routines;
        routines = answer.routines ?? new string[0];
        // Called off for good: stop doing it now too.
        if (before.Contains(command) && !routines.Contains(command)) command = "";
        if (!string.IsNullOrEmpty(answer.order))
        {
            command = answer.order == "stop" ? "" : answer.order;
            left = 3;
        }
        Changed();
    }

    // What can be asked for. Add words your players may use and more lines are understood: ["pick apples", "fruit", "hungry"]
    string Orders => game.korean
        ? @"{""recover"": ""물약 마시기"", ""fight"": [""근처의 적과 싸우기"", ""슬라임"", ""몬스터""], ""follow"": ""플레이어 따라가기"",
            ""store"": [""사과를 상자에 넣기"", ""상자"", ""딴 것 넣기""], ""rest"": ""제자리에서 기다리기"", ""farm"": [""사과 따 오기"", ""과일"", ""배고파""],
            ""stop"": [""하던 일 그만두기"", ""멈추기"", ""그만 따라가기""]}"
        : @"{""recover"": ""drink a potion"", ""fight"": [""fight the enemy nearby"", ""slime"", ""monster""], ""follow"": ""follow the player"",
            ""store"": [""put the apples in the chest"", ""chest"", ""what you picked""], ""rest"": ""wait here"", ""farm"": [""pick apples"", ""fruit"", ""hungry""],
            ""stop"": [""stop the current task"", ""halt"", ""stop following""]}";
    // What is kept when the player says "from now on"
    string Routines => game.korean ? @"{""farm"": ""한가할 때 사과 따기""}" : @"{""farm"": ""pick apples when free""}";

    [Serializable] public class Decision { public string action, rule, reason; public Rule[] trace; }
    [Serializable] public class Rule { public string id, name; }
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
