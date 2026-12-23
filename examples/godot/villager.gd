extends Node
# The villager's mind. Same as guard.gd, but without an owner: she takes no orders.

const URL := "http://127.0.0.1:18770"
const ACTIONS := ["retreat", "chat", "return_home", "rest"]
@export var npc := "villager"
var revision := 1
var last_used := {}

var game: Node  # main.gd
var body: CharacterBody3D  # person.gd
var home: Vector3
var action := "rest"

# [Blank 1] The real values from the game.
func state() -> Dictionary:
	return {
		"hp": 1.0,
		"danger": game.slime != null,
	}

func signals() -> Dictionary:
	return {
		"near": body.global_position.distance_to(game.player.global_position),
	}

# [Blank 2] True when this action is possible right now.
func can(what: String) -> bool:
	match what:
		"retreat": return game.slime != null
		"chat": return true
		"return_home": return body.global_position.distance_to(home) > 0.6
		"rest": return true
	return false

# [Blank 3] The real action. This only notes it; _physics_process carries on until the next decision.
func perform(what: String) -> void:
	action = what
	body.doing = game.words[what]
	if what == "chat":
		show_line(game.words["hello"])

func _physics_process(_delta: float) -> void:
	match action:
		"retreat": body.walk_to(game.SHELTER, 4.0)
		"return_home": body.walk_to(home, 2.0)
		_:
			body.stop()
			body.face(game.player.global_position)

# [Blank 4] Show the line in a speech bubble and the chat.
func show_line(line: String) -> void:
	body.say(line)
	game.chat(body.title, line)

# Call this when something changes, such as a new enemy. Answers to older questions are dropped.
func changed() -> void:
	revision += 1

func _ready() -> void:
	while is_inside_tree():
		await think()
		await get_tree().create_timer(0.5).timeout

func think() -> void:
	var asked := revision
	var now := int(Time.get_unix_time_from_system())
	var options := []
	for action in ACTIONS:
		if can(action):
			options.append({"id": action, "kind": action})
	var answer = await post("/act", {"npc": npc, "revision": revision, "now": now, "state": state(), "signals": signals(),
		"options": options, "last_used": last_used})
	# Do nothing if the situation changed while waiting.
	if answer == null or answer["action"] == null or asked != revision or not can(answer["action"]):
		return
	perform(answer["action"])
	if answer["rule"] != null:
		last_used[answer["rule"]] = now

# Call this when a player speaks to this character. Only the owner can give orders.
func hear(player: String, text: String) -> void:
	var said := {"npc": npc, "player": player, "text": text, "orders": {}}
	var answer = await post("/say", said)
	if answer == null:
		return
	if answer["line"] != "":
		show_line(answer["line"])

func post(path: String, data: Dictionary):
	var http := HTTPRequest.new()
	http.timeout = 30
	add_child(http)
	var result = null
	if http.request(URL + path, ["Content-Type: application/json"], HTTPClient.METHOD_POST, JSON.stringify(data)) == OK:
		var reply = await http.request_completed
		var text: String = reply[3].get_string_from_utf8()
		if reply[1] == 200:
			result = JSON.parse_string(text)
		else:
			push_warning("game_ai: " + (text if text else "no answer from " + URL + ". Is the module running?"))
	http.queue_free()
	return result
