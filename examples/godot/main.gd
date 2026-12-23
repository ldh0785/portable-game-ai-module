extends Node3D
# A small village: you, your guard and a villager. WASD walks, Enter talks, F2 brings a slime.
# The two characters are run by guard.gd and villager.gd. This file is only the game around them.

const Person := preload("person.gd")
const Guard := preload("guard.gd")
const Villager := preload("villager.gd")
const Slime := preload("slime.gd")
const TREE := Vector3(5.4, 0, -1.2)
const CHEST := Vector3(1.2, 0, -2.4)
const SHELTER := Vector3(-6.2, 0, -1.6)

var korean := OS.get_locale_language() == "ko"
var words := {}
var player_name := ""
var player: CharacterBody3D
var guard: Node
var villager: Node
var slime: Node3D
var stored := 0  # apples in the chest
var _spoke_to: Node
var _camera := Camera3D.new()
var _count := Label3D.new()
var _entry := LineEdit.new()
var _lines := RichTextLabel.new()
var _panel := RichTextLabel.new()

func t(ko: String, en: String) -> String:
	return ko if korean else en

func _ready() -> void:
	for argument in OS.get_cmdline_user_args():  # godot --path . -- --en
		if argument in ["--ko", "--en"]:
			korean = argument == "--ko"
	words = {"rest": t("쉬기", "resting"), "chat": t("인사", "greeting"), "hello": t("안녕하세요!", "Hello there!"),
		"retreat": t("도망", "running away"), "return_home": t("돌아가기", "going back"), "follow": t("따라가기", "following"),
		"fight": t("싸우기", "fighting"), "recover": t("물약 마시기", "drinking a potion"), "farm": t("사과 따기", "picking apples"),
		"store": t("상자에 넣기", "filling the chest")}
	player_name = t("하나", "Emma")
	build_world()
	build_screen()
	player = Person.new(player_name, Color("d9534f"), Color("3b2a20"))
	player.position = Vector3(0.5, 0, 2.2)
	add_child(player)
	guard = add_mind(Guard.new(), t("로크", "Rook"), Color("4a6fb5"), Color("6b4a2b"), Vector3(2.4, 0, 1.2))
	villager = Villager.new()
	villager.home = Vector3(-2.6, 0, 0.4)
	add_mind(villager, t("리나", "Lina"), Color("e29ab4"), Color("8a4b2a"), villager.home)
	guard.decided.connect(show_decision)
	chat("", t("WASD 걷기 · Enter 말하기 · F2 슬라임 부르기", "WASD to walk · Enter to talk · F2 to bring a slime"))

func add_mind(mind: Node, called: String, shirt: Color, hair: Color, at: Vector3) -> Node:
	var body := Person.new(called, shirt, hair)
	body.position = at
	add_child(body)
	mind.game = self
	mind.body = body
	if mind is Guard:
		mind.owner_name = player_name
		mind.ORDERS = Guard.ORDERS_KO if korean else Guard.ORDERS_EN
		mind.ROUTINES = Guard.ROUTINES_KO if korean else Guard.ROUTINES_EN
	body.add_child(mind)
	return mind

func _physics_process(_delta: float) -> void:
	var way := Vector3.ZERO
	if not _entry.has_focus():
		way.x = float(Input.is_physical_key_pressed(KEY_D)) - float(Input.is_physical_key_pressed(KEY_A))
		way.z = float(Input.is_physical_key_pressed(KEY_S)) - float(Input.is_physical_key_pressed(KEY_W))
	if way != Vector3.ZERO:
		player.walk_to(player.global_position + way, 4.0)
	elif not player.has_meta("led"):
		player.stop()
	var middle := player.global_position.lerp(guard.body.global_position, 0.4)
	_camera.position = _camera.position.lerp(middle + Vector3(1.6, 6.8, 9.2), 0.06)
	_count.text = t("상자 %d", "chest %d") % stored

func _unhandled_key_input(event: InputEvent) -> void:
	if not event.pressed or event.echo:
		return
	if event.keycode == KEY_ENTER:
		_entry.grab_focus()
	elif event.keycode == KEY_F2:
		bring_slime()

func bring_slime() -> void:
	if slime:
		return
	slime = Slime.new()
	slime.prey = guard
	slime.position = guard.body.global_position + Vector3(-5, 0, -2)
	slime.tree_exited.connect(func():
		slime = null
		if guard.command == "fight":
			guard.finished()
		guard.changed()
		villager.changed())
	add_child(slime)
	guard.changed()
	villager.changed()

# Whom a line is for: the one it names, else the one spoken to last if still near, else the nearest.
func speak(text: String) -> void:
	text = text.strip_edges()
	_entry.clear()
	_entry.release_focus()
	if text == "":
		return
	chat(player_name, text)
	var best: Node
	var best_score := -INF
	for mind in [guard, villager]:
		var far: float = player.global_position.distance_to(mind.body.global_position)
		var score := (200 if mind.body.title.to_lower() in text.to_lower() else 0) + (100 if mind == _spoke_to else 0) - far
		if far <= 12 and score > best_score:
			best = mind
			best_score = score
	if best:
		_spoke_to = best
		best.hear(player_name, text)

func chat(who: String, line: String) -> void:
	_lines.append_text(("[color=#ffd866]%s[/color]  " % who if who else "") + line.replace("[", "[lb]") + "\n")

# What the game told the module, what the module chose, and what the game did with it.
func show_decision(asked: Dictionary, answer: Dictionary, done: bool) -> void:
	var list := []
	for option in asked["options"]:
		list.append(words[option["id"]])
	var why := {"command": t("지시받음", "ordered"), "routine": t("기억해 둔 일", "kept routine")}
	var reason: String = why.get(answer["reason"], "")
	for row in answer["trace"]:
		if reason == "" and row["id"] == answer["rule"]:
			reason = row["name"]
	_panel.text = "\n".join([
		"[color=#8fd3ff]%s[/color]" % t("게임이 알림", "The game says"),
		t("체력 %d%% · 거리 %.1f · 적 %s", "health %d%% · distance %.1f · enemy %s") % [asked["state"]["hp"] * 100, asked["state"]["distance"],
			t("있음", "yes") if asked["signals"]["enemy"] else t("없음", "no")],
		t("바구니 %d/5 · 지시 %s", "basket %d/5 · order %s") % [asked["signals"]["basket"], words.get(asked["state"]["command"], "-")],
		t("기억한 루틴 %s", "kept routine %s") % (words["farm"] if "farm" in asked["routines"] else "-"),
		t("가능: ", "possible: ") + ", ".join(list), "",
		"[color=#a5e887]%s[/color]" % t("모듈이 고름", "The module picks"),
		"[b]%s[/b]" % words.get(answer["action"], "-"), t("이유: ", "why: ") + reason, "",
		"[color=#ffb37a]%s[/color]" % t("게임이 함", "The game does"),
		t("다시 확인하고 실행", "checked again, done") if done else t("상황이 바뀌어 버림", "dropped, things changed")])

func build_world() -> void:
	var sky := WorldEnvironment.new()
	sky.environment = Environment.new()
	sky.environment.background_mode = Environment.BG_COLOR
	sky.environment.background_color = Color("a9d6ef")
	sky.environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	sky.environment.ambient_light_color = Color("dfe9ff")
	sky.environment.ambient_light_energy = 0.45
	add_child(sky)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-52, -35, 0)
	sun.light_energy = 0.75
	sun.shadow_enabled = true
	add_child(sun)
	_camera.position = Vector3(1, 6.2, 10)
	_camera.rotation_degrees.x = -32
	_camera.fov = 52
	add_child(_camera)
	shape(BoxMesh.new(), Vector3(90, 0.2, 90), Vector3(0, -0.1, 0), Color("7fb865"))
	shape(BoxMesh.new(), Vector3(16, 0.04, 1.6), Vector3(-1, 0, 0.9), Color("d5bd8b"))
	shape(CylinderMesh.new(), Vector3(0.45, 1.1, 0.45), TREE + Vector3(0, 1.1, 0), Color("7a5230"), true)
	for leaf in [Vector3(0, 2.9, 0), Vector3(0.8, 2.5, 0.2), Vector3(-0.8, 2.5, 0.1), Vector3(0, 2.4, -0.7)]:
		shape(SphereMesh.new(), Vector3(2, 1.7, 2), TREE + leaf, Color("4c8f45"))
	for apple in [Vector3(0.5, 2.3, 1), Vector3(-0.6, 2.5, 0.95), Vector3(0.1, 3, 1), Vector3(1.4, 2.6, 0.9), Vector3(-1.2, 2.1, 0.9)]:
		shape(SphereMesh.new(), Vector3(0.24, 0.24, 0.24), TREE + apple, Color("d8392f"))
	shape(BoxMesh.new(), Vector3(1, 0.55, 0.7), CHEST + Vector3(0, 0.28, 0), Color("9b6a35"), true)
	shape(BoxMesh.new(), Vector3(1.06, 0.18, 0.76), CHEST + Vector3(0, 0.62, 0), Color("6f4a22"))
	_count.position = CHEST + Vector3(0, 1.1, 0)
	_count.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	_count.font_size = 34
	_count.outline_size = 12
	_count.pixel_size = 0.0075
	add_child(_count)
	shape(BoxMesh.new(), Vector3(3.6, 2.4, 2.6), Vector3(-5.6, 1.2, -4), Color("e8d9bd"), true)
	shape(PrismMesh.new(), Vector3(4.2, 1.4, 3), Vector3(-5.6, 3.1, -4), Color("b5523b"))
	shape(BoxMesh.new(), Vector3(0.8, 1.5, 0.1), Vector3(-5.6, 0.75, -2.68), Color("6f4a22"))

func shape(mesh: PrimitiveMesh, size: Vector3, at: Vector3, color: Color, solid := false) -> void:
	var part := MeshInstance3D.new()
	part.mesh = mesh
	part.scale = size
	part.position = at
	part.material_override = StandardMaterial3D.new()
	part.material_override.albedo_color = color
	add_child(part)
	if solid:
		part.create_convex_collision()

func build_screen() -> void:
	var screen := CanvasLayer.new()
	add_child(screen)
	for box in [[_lines, Rect2(12, 430, 600, 124)], [_panel, Rect2(716, 12, 232, 300)]]:
		var back := StyleBoxFlat.new()
		back.bg_color = Color(0, 0, 0, 0.55)
		back.set_corner_radius_all(6)
		back.set_content_margin_all(8)
		box[0].add_theme_stylebox_override("normal", back)
		box[0].add_theme_font_size_override("normal_font_size", 15 if box[0] == _lines else 13)
		box[0].add_theme_font_size_override("bold_font_size", 16)
		box[0].bbcode_enabled = true
		box[0].scroll_following = box[0] == _lines
		box[0].scroll_active = box[0] == _lines
		box[0].mouse_filter = Control.MOUSE_FILTER_IGNORE
		box[0].position = box[1].position
		box[0].size = box[1].size
		screen.add_child(box[0])
	_entry.position = Vector2(12, 560)
	_entry.size = Vector2(600, 30)
	_entry.max_length = 120
	_entry.placeholder_text = t("Enter를 누르고 말하세요. 예) 로크, 사과 좀 따 줘", "Press Enter and speak: Rook, could you pick some apples?")
	_entry.text_submitted.connect(speak)
	screen.add_child(_entry)
