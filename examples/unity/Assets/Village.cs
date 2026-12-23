using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

/// A small village: you, your guard and a villager. WASD walks, Enter talks, F2 brings a slime.
/// The two characters are run by Guard.cs and Villager.cs. This file is only the game around them.
/// It builds itself when you press Play, so any empty scene will do.
public class Village : MonoBehaviour
{
    public static readonly Vector3 Tree = new Vector3(5.4f, 0, 1.2f), Chest = new Vector3(1.2f, 0, 2.4f), Shelter = new Vector3(-6.2f, 0, 1.6f);
    public bool korean;
    public Person player;
    public Guard guard;
    public Villager villager;
    public Slime slime;
    public int stored;   // apples in the chest
    public Vector3? lead;   // walks the player there, for recordings
    public readonly List<string> lines = new List<string>();
    readonly HashSet<KeyCode> held = new HashSet<KeyCode>();
    Dictionary<string, string> words;
    MonoBehaviour spokeTo;
    Camera view;
    string entry = "", panel = "";
    bool typing;
    GUIStyle box, small, bubble, field;

    [RuntimeInitializeOnLoadMethod]
    static void Begin() => new GameObject("Village").AddComponent<Village>();

    string T(string ko, string en) => korean ? ko : en;
    public string Word(string id) => words.TryGetValue(id ?? "", out var word) ? word : "-";

    void Awake()
    {
        var asked = Environment.GetCommandLineArgs();   // -ko or -en, else the language of the computer
        korean = asked.Contains("-ko") || !asked.Contains("-en") && Application.systemLanguage == SystemLanguage.Korean;
        Application.runInBackground = true;
        words = new Dictionary<string, string> {
            ["rest"] = T("쉬기", "resting"), ["chat"] = T("인사", "greeting"), ["hello"] = T("안녕하세요!", "Hello there!"),
            ["retreat"] = T("도망", "running away"), ["return_home"] = T("돌아가기", "going back"), ["follow"] = T("따라가기", "following"),
            ["fight"] = T("싸우기", "fighting"), ["recover"] = T("물약 마시기", "drinking a potion"), ["farm"] = T("사과 따기", "picking apples"),
            ["store"] = T("상자에 넣기", "filling the chest") };
        BuildWorld();
        player = Person.Create(T("하나", "Emma"), new Color(0.85f, 0.33f, 0.31f), new Color(0.23f, 0.16f, 0.13f), new Vector3(0.5f, 0, -2.2f));
        var rook = Person.Create(T("로크", "Rook"), new Color(0.29f, 0.44f, 0.71f), new Color(0.42f, 0.29f, 0.17f), new Vector3(2.4f, 0, -1.2f));
        guard = rook.gameObject.AddComponent<Guard>();
        guard.game = this;
        guard.body = rook;
        guard.owner = player.title;
        guard.Decided += ShowDecision;
        var lina = Person.Create(T("리나", "Lina"), new Color(0.89f, 0.6f, 0.71f), new Color(0.54f, 0.29f, 0.16f), new Vector3(-2.6f, 0, -0.4f));
        villager = lina.gameObject.AddComponent<Villager>();
        villager.game = this;
        villager.body = lina;
        villager.home = lina.transform.position;
        Chat("", T("WASD 걷기 · Enter 말하기 · F2 슬라임 부르기", "WASD to walk · Enter to talk · F2 to bring a slime"));
    }

    void Update()
    {
        var way = Vector3.zero;
        if (held.Contains(KeyCode.D)) way.x++;
        if (held.Contains(KeyCode.A)) way.x--;
        if (held.Contains(KeyCode.W)) way.z++;
        if (held.Contains(KeyCode.S)) way.z--;
        if (lead.HasValue) { if (player.WalkTo(lead.Value, 4)) lead = null; }
        else if (way != Vector3.zero) player.WalkTo(player.transform.position + way, 4);
        else player.Stop();
        var middle = Vector3.Lerp(player.transform.position, guard.body.transform.position, 0.4f);
        view.transform.position = Vector3.Lerp(view.transform.position, middle + new Vector3(1.6f, 6.8f, -9.2f), 3.6f * Time.deltaTime);
    }

    public void BringSlime()
    {
        if (slime != null) return;
        slime = new GameObject("Slime").AddComponent<Slime>();
        slime.game = this;
        slime.prey = guard;
        slime.transform.position = guard.body.transform.position + new Vector3(-5, 0, 2);
        guard.Changed();
        villager.Changed();
    }

    public void SlimeGone()
    {
        Destroy(slime.gameObject);
        slime = null;
        if (guard.command == "fight") guard.Finished();
        guard.Changed();
        villager.Changed();
    }

    /// Whom a line is for: the one it names, else the one spoken to last if still near, else the nearest.
    public void Speak(string text)
    {
        text = text.Trim();
        if (text == "") return;
        Chat(player.title, text);
        float Score(MonoBehaviour mind, Person body) => (text.IndexOf(body.title, StringComparison.OrdinalIgnoreCase) >= 0 ? 200 : 0)
            + (mind == spokeTo ? 100 : 0) - player.Distance(body.transform.position);
        bool toGuard = Score(guard, guard.body) >= Score(villager, villager.body);
        if (player.Distance((toGuard ? guard.body : villager.body).transform.position) > 12) return;
        spokeTo = toGuard ? (MonoBehaviour)guard : villager;
        if (toGuard) guard.Hear(player.title, text);
        else villager.Hear(player.title, text);
    }

    public void Chat(string who, string line) => lines.Add(who == "" ? line : $"<color=#ffd866>{who}</color>  " + line.Replace("<", "‹"));

    // What the game told the module, what the module chose, and what the game did with it.
    void ShowDecision(Guard.Decision answer, bool done)
    {
        var possible = new[] { "recover", "fight", "follow", "store", "rest", "farm" }.Where(guard.Can).Select(Word);
        string why = answer.reason == "command" ? T("지시받음", "ordered") : answer.reason == "routine" ? T("기억해 둔 일", "kept routine")
            : answer.trace?.FirstOrDefault(x => x.id == answer.rule)?.name ?? "";
        panel = string.Join("\n",
            $"<color=#8fd3ff>{T("게임이 알림", "The game says")}</color>",
            T($"체력 {guard.hp:0}% · 거리 {guard.PlayerDistance:0.0} · 적 {(slime ? "있음" : "없음")}",
              $"health {guard.hp:0}% · distance {guard.PlayerDistance:0.0} · enemy {(slime ? "yes" : "no")}"),
            T("바구니 ", "basket ") + guard.apples + T("/5 · 지시 ", "/5 · order ") + Word(guard.command),
            T("기억한 루틴 ", "kept routine ") + (guard.routines.Contains("farm") ? Word("farm") : "-"),
            T("가능: ", "possible: ") + string.Join(", ", possible), "",
            $"<color=#a5e887>{T("모듈이 고름", "The module picks")}</color>",
            $"<b>{Word(answer.action)}</b>", T("이유: ", "why: ") + why, "",
            $"<color=#ffb37a>{T("게임이 함", "The game does")}</color>",
            done ? T("다시 확인하고 실행", "checked again, done") : T("상황이 바뀌어 버림", "dropped, things changed"));
    }

    void BuildWorld()
    {
        foreach (var other in FindObjectsByType<Camera>(FindObjectsSortMode.None)) other.gameObject.SetActive(false);
        foreach (var other in FindObjectsByType<Light>(FindObjectsSortMode.None)) other.gameObject.SetActive(false);
        view = new GameObject("View").AddComponent<Camera>();
        view.clearFlags = CameraClearFlags.SolidColor;
        view.backgroundColor = new Color(0.66f, 0.84f, 0.94f);
        view.fieldOfView = 52;
        view.transform.SetPositionAndRotation(new Vector3(1, 6.2f, -10), Quaternion.Euler(32, 0, 0));
        var sun = new GameObject("Sun").AddComponent<Light>();
        sun.type = LightType.Directional;
        sun.shadows = LightShadows.Soft;
        sun.intensity = 0.9f;
        sun.transform.rotation = Quaternion.Euler(52, 35, 0);
        RenderSettings.ambientMode = UnityEngine.Rendering.AmbientMode.Flat;
        RenderSettings.ambientLight = new Color(0.5f, 0.53f, 0.58f);
        Shape(PrimitiveType.Cube, new Vector3(90, 0.2f, 90), new Vector3(0, -0.1f, 0), new Color(0.5f, 0.72f, 0.4f));
        Shape(PrimitiveType.Cube, new Vector3(16, 0.04f, 1.6f), new Vector3(-1, 0, -0.9f), new Color(0.84f, 0.74f, 0.55f));
        Shape(PrimitiveType.Cylinder, new Vector3(0.45f, 1.1f, 0.45f), Tree + Vector3.up * 1.1f, new Color(0.48f, 0.32f, 0.19f));
        foreach (var leaf in new[] { new Vector3(0, 2.9f, 0), new Vector3(0.8f, 2.5f, -0.2f), new Vector3(-0.8f, 2.5f, -0.1f), new Vector3(0, 2.4f, 0.7f) })
            Shape(PrimitiveType.Sphere, new Vector3(2, 1.7f, 2), Tree + leaf, new Color(0.3f, 0.56f, 0.27f));
        foreach (var apple in new[] { new Vector3(0.5f, 2.3f, -1), new Vector3(-0.6f, 2.5f, -0.95f), new Vector3(0.1f, 3, -1), new Vector3(1.4f, 2.6f, -0.9f), new Vector3(-1.2f, 2.1f, -0.9f) })
            Shape(PrimitiveType.Sphere, Vector3.one * 0.24f, Tree + apple, new Color(0.85f, 0.22f, 0.18f));
        Shape(PrimitiveType.Cube, new Vector3(1, 0.55f, 0.7f), Chest + Vector3.up * 0.28f, new Color(0.61f, 0.42f, 0.21f));
        Shape(PrimitiveType.Cube, new Vector3(1.06f, 0.18f, 0.76f), Chest + Vector3.up * 0.62f, new Color(0.44f, 0.29f, 0.13f));
        var house = new Vector3(-5.6f, 0, 4);
        Shape(PrimitiveType.Cube, new Vector3(3.6f, 2.1f, 2.6f), house + Vector3.up * 1.05f, new Color(0.91f, 0.85f, 0.74f));
        Shape(PrimitiveType.Cube, new Vector3(2.5f, 2.5f, 2.55f), house + Vector3.up * 2.1f, new Color(0.91f, 0.85f, 0.74f))
            .transform.rotation = Quaternion.Euler(0, 0, 45);
        foreach (int side in new[] { -1, 1 })
            Shape(PrimitiveType.Cube, new Vector3(2.9f, 0.14f, 3), house + new Vector3(1.02f * side, 2.92f, 0), new Color(0.71f, 0.32f, 0.23f))
                .transform.rotation = Quaternion.Euler(0, 0, -45 * side);
        Shape(PrimitiveType.Cube, new Vector3(0.8f, 1.5f, 0.1f), house + new Vector3(0, 0.75f, -1.32f), new Color(0.44f, 0.29f, 0.13f));
    }

    GameObject Shape(PrimitiveType shape, Vector3 size, Vector3 at, Color color) => Person.Part(shape, size, at, color, transform);

    void OnGUI()
    {
        Keys(Event.current);
        if (box == null)
        {
            var dark = new Texture2D(1, 1);
            dark.SetPixel(0, 0, new Color(0, 0, 0, 0.62f));
            dark.Apply();
            box = new GUIStyle { fontSize = 13, richText = true, wordWrap = true, padding = new RectOffset(9, 9, 7, 7) };
            box.normal.background = dark;
            box.normal.textColor = Color.white;
            field = new GUIStyle(box) { fontSize = 15, richText = false, wordWrap = false };
            small = new GUIStyle { fontSize = 13, alignment = TextAnchor.LowerCenter, wordWrap = true };
            bubble = new GUIStyle(small) { fontSize = 16, fontStyle = FontStyle.Bold };
        }
        float scale = Screen.height / 600f, width = Screen.width / scale;
        GUI.matrix = Matrix4x4.Scale(new Vector3(scale, scale, 1));
        Label(Chest + Vector3.up, T("상자 ", "chest ") + stored, small, Color.white, scale);
        foreach (var person in new[] { player, villager.body, guard.body })
        {
            Label(person.transform.position + Vector3.up * 1.95f, person.title + (person.doing == "" ? "" : " - " + person.doing), small, Color.white, scale);
            Label(person.transform.position + Vector3.up * 2.4f, person.speech, bubble, new Color(1, 0.95f, 0.72f), scale);
        }
        GUI.Label(new Rect(width - 244, 12, 232, 262), panel, box);
        box.fontSize = 15;
        GUI.Label(new Rect(12, 430, 600, 124), string.Join("\n", lines.Skip(lines.Count - 5)), box);
        box.fontSize = 13;
        GUI.SetNextControlName("entry");
        if (typing)
        {
            entry = GUI.TextField(new Rect(12, 560, 600, 30), entry, 120, field);
            GUI.FocusControl("entry");
        }
        else GUI.Label(new Rect(12, 560, 600, 30), T("Enter를 누르고 말하세요. 예) 로크, 사과 좀 따 줘", "Press Enter and speak: Rook, could you pick some apples?"), field);
    }

    void Keys(Event input)
    {
        if (input.type == EventType.KeyUp) held.Remove(input.keyCode);
        if (input.type != EventType.KeyDown) return;
        if (input.keyCode == KeyCode.Return || input.keyCode == KeyCode.KeypadEnter)
        {
            if (typing) Speak(entry);
            typing = !typing;
            entry = "";
            held.Clear();
            input.Use();
        }
        else if (input.keyCode == KeyCode.F2) BringSlime();
        else if (!typing) held.Add(input.keyCode);
    }

    void Label(Vector3 at, string text, GUIStyle style, Color color, float scale)
    {
        if (string.IsNullOrEmpty(text)) return;
        var point = view.WorldToScreenPoint(at);
        var area = new Rect(point.x / scale - 130, (Screen.height - point.y) / scale - 60, 260, 60);
        style.normal.textColor = Color.black;
        foreach (var shift in new[] { new Vector2(-1, 0), new Vector2(1, 0), new Vector2(0, -1), new Vector2(0, 1) })
            GUI.Label(new Rect(area.position + shift, area.size), text, style);
        style.normal.textColor = color;
        GUI.Label(area, text, style);
    }
}
