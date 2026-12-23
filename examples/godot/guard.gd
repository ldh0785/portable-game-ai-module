extends Node
# The guard's mind. Portable AI Studio wrote this code ("Connect to your game", Godot); the parts
# marked [Blank 1] to [Blank 4] are filled in for this game.

signal decided(asked: Dictionary, answer: Dictionary, done: bool)  # for the panel on the right

const URL := "http://127.0.0.1:18770"
const ACTIONS := ["recover", "fight", "follow", "store", "rest", "farm"]
# What can be asked for. Add words your players may use and more lines are understood: ["pick apples", "fruit", "hungry"]
const ORDERS_EN := {"recover": "drink a potion", "fight": ["fight the enemy nearby", "slime", "monster"], "follow": "follow the player",
	"store": ["put the apples in the chest", "chest", "what you picked"], "rest": "wait here", "farm": ["pick apples", "fruit", "hungry"],
	"stop": ["stop the current task", "halt", "stop following"]}
const ORDERS_KO := {"recover": "물약 마시기", "fight": ["근처의 적과 싸우기", "슬라임", "몬스터"], "follow": "플레이어 따라가기",
	"store": ["사과를 상자에 넣기", "상자", "딴 것 넣기"], "rest": "제자리에서 기다리기", "farm": ["사과 따 오기", "과일", "배고파"],
	"stop": ["하던 일 그만두기", "멈추기", "그만 따라가기"]}
# What is kept when the player says "from now on"
const ROUTINES_EN := {"farm": "pick apples when free"}
const ROUTINES_KO := {"farm": "한가할 때 사과 따기"}
var ORDERS: Dictionary
var ROUTINES: Dictionary
@export var owner_name := "player1"
var command := ""
var routines := []
@export var npc := "guard"
var revision := 1
var last_used := {}

const BASKET := 5  # how many apples it holds
var game: Node  # main.gd
var body: CharacterBody3D  # person.gd
var hp := 100.0
var potions := 1
var apples := 0
var action := "rest"
var _left := 0  # apples to pick for one order
var _work := 0.0

# [Blank 1] The real values from the game.
func state() -> Dictionary:
	return {
		"hp": hp / 100,
		"danger": false,
		"distance": distance(game.player),
		"owner": owner_name, "issuer": owner_name, "command": command,
	}

func signals() -> Dictionary:
	return {
		"enemy": game.slime != null,
		"basket": apples,
	}

# [Blank 2] True when this action is possible right now.
func can(what: String) -> bool:
	match what:
		"recover": return potions > 0 and hp < 100
		"fight": return game.slime != null
		"follow": return distance(game.player) > 2.5 or command == "follow"
		"store": return apples > 0
		"rest": return true
		"farm": return apples < BASKET
	return false

# [Blank 3] The real action. This only notes it; _physics_process carries on until the next decision.
func perform(what: String) -> void:
	if what != action:
		_work = 0
	action = what
	body.doing = game.words[what]

func _physics_process(delta: float) -> void:
	body.working = false
	match action:
		"rest":
			body.stop()
			body.face(game.player.global_position)
		"follow":
			body.walk_to(game.player.global_position, 3.6, 2.0)
		"fight":
			if game.slime and body.walk_to(game.slime.global_position, 3.6, 1.4):
				body.face(game.slime.global_position)
				body.working = true
				game.slime.hurt(20 * delta)
		"recover":
			body.stop()
			if can("recover") and works(1.0, delta):
				potions -= 1
				hp = minf(100, hp + 70)
				changed()
		"farm":
			if can("farm") and body.walk_to(game.TREE, 3.0, 1.2):
				body.working = true
				if works(1.0, delta):
					apples += 1
					_left -= 1
					if command == "farm" and _left <= 0:
						finished()
					changed()
		"store":
			if body.walk_to(game.CHEST, 3.0, 1.2) and apples > 0:
				game.stored += apples
				apples = 0
				if command == "store":
					finished()
				changed()

func works(seconds: float, delta: float) -> bool:
	_work += delta
	if _work < seconds:
		return false
	_work = 0
	return true

func distance(other: Node3D) -> float:
	return body.global_position.distance_to(other.global_position)

func hit(damage: float) -> void:
	var before := hp
	hp = maxf(1, hp - damage)
	if before > 30 and hp <= 30:
		changed()

# [Blank 4] Show the line in a speech bubble and the chat.
func show_line(line: String) -> void:
	body.say(line)
	game.chat(body.title, line)

# Call this when something changes, such as a new enemy. Answers to older questions are dropped.
func changed() -> void:
	revision += 1

# Call this when an order is finished.
func finished() -> void:
	command = ""
	changed()

func _ready() -> void:
	hear(owner_name, "")   # loads what was kept before
	while is_inside_tree():
		await think()
		await get_tree().create_timer(0.5).timeout

func think() -> void:
	var asked := revision
	var now := int(Time.get_unix_time_from_system())
	var options := []
	for action in ACTIONS:
		if can(action):
			options.append({"id": action, "kind": action, "target": owner_name if action == "follow" else ""})
	var question := {"npc": npc, "revision": revision, "now": now, "state": state(), "signals": signals(),
		"options": options, "last_used": last_used, "routines": routines}
	var answer = await post("/act", question)
	# Do nothing if the situation changed while waiting.
	if answer == null or answer["action"] == null or asked != revision or not can(answer["action"]):
		if answer != null:
			decided.emit(question, answer, false)
		return
	perform(answer["action"])
	if answer["rule"] != null:
		last_used[answer["rule"]] = now
	decided.emit(question, answer, true)

# Call this when a player speaks to this character. Only the owner can give orders.
func hear(player: String, text: String) -> void:
	var said := {"npc": npc, "player": player, "text": text, "orders": {}}
	var mine := player == owner_name
	if mine:
		said["orders"] = ORDERS
		said["routines"] = ROUTINES
	var answer = await post("/say", said)
	if answer == null:
		return
	if answer["line"] != "":
		show_line(answer["line"])
	if mine:
		# Called off for good: stop doing it now too.
		if command in routines and not command in answer["routines"]:
			command = ""
		routines = answer["routines"]
		if answer["order"] != null:
			command = "" if answer["order"] == "stop" else answer["order"]
			_left = 3
		changed()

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
