extends CharacterBody3D
# A figure made of simple shapes. It only knows how to look, walk and speak. What to do is decided elsewhere.

var title := ""
var doing := "":
	set(value):
		doing = value
		_name.text = title + (" - " + doing if doing else "")
var working := false  # swings the arms

var _name := Label3D.new()
var _bubble := Label3D.new()
var _look := Node3D.new()
var _limbs := []
var _speech := 0.0
var _clock := 0.0

func _init(called: String, shirt: Color, hair: Color) -> void:
	title = called
	collision_layer = 2  # people pass through each other, but not through trees
	collision_mask = 1
	var hull := CollisionShape3D.new()
	hull.shape = CapsuleShape3D.new()
	hull.shape.radius = 0.3
	hull.shape.height = 1.6
	hull.position.y = 0.8
	add_child(hull)
	add_child(_look)
	var skin := Color("f0c8a0")
	_part(BoxMesh.new(), Vector3(0.5, 0.6, 0.28), Vector3(0, 0.95, 0), shirt, _look)
	_part(SphereMesh.new(), Vector3(0.46, 0.46, 0.46), Vector3(0, 1.48, 0), skin, _look)
	_part(SphereMesh.new(), Vector3(0.5, 0.34, 0.5), Vector3(0, 1.62, 0.04), hair, _look)
	for side in [-1, 1]:
		_part(SphereMesh.new(), Vector3(0.06, 0.08, 0.04), Vector3(0.09 * side, 1.47, -0.22), Color("2b2118"), _look)
		for limb in [[0.33, 1.22, 0.55, 0.13, shirt.darkened(0.2)], [0.13, 0.66, 0.66, 0.17, Color("4a4238")]]:
			var joint := Node3D.new()
			joint.position = Vector3(limb[0] * side, limb[1], 0)
			_look.add_child(joint)
			_part(BoxMesh.new(), Vector3(limb[3], limb[2], limb[3]), Vector3(0, -limb[2] / 2, 0), limb[4], joint)
			_limbs.append(joint)
	for label in [_name, _bubble]:
		label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		label.no_depth_test = true
		label.outline_size = 14
		label.pixel_size = 0.0075
		label.vertical_alignment = VERTICAL_ALIGNMENT_BOTTOM
		add_child(label)
	_name.position.y = 1.95
	_name.font_size = 34
	_bubble.position.y = 2.35
	_bubble.font_size = 42
	_bubble.modulate = Color("fff3b8")
	_bubble.width = 620
	_bubble.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	doing = ""

func _part(mesh: PrimitiveMesh, size: Vector3, at: Vector3, color: Color, parent: Node3D) -> void:
	var part := MeshInstance3D.new()
	part.mesh = mesh
	part.scale = size
	part.position = at
	var paint := StandardMaterial3D.new()
	paint.albedo_color = color
	part.material_override = paint
	parent.add_child(part)

func say(line: String) -> void:
	_bubble.text = line
	_speech = 3.0 + line.length() * 0.06

func face(target: Vector3) -> void:
	var way := target - global_position
	way.y = 0
	if way.length() > 0.05:
		_look.rotation.y = lerp_angle(_look.rotation.y, atan2(-way.x, -way.z), 0.2)

# Walks toward a point. Call it every physics step. Returns true on arrival.
func walk_to(target: Vector3, speed: float, reach := 0.3) -> bool:
	var way := target - global_position
	way.y = 0
	if way.length() <= reach:
		velocity = Vector3.ZERO
		return true
	velocity = way.normalized() * speed
	face(target)
	move_and_slide()
	return false

func stop() -> void:
	velocity = Vector3.ZERO

func _process(delta: float) -> void:
	_clock += delta
	_speech -= delta
	if _speech <= 0:
		_bubble.text = ""
	var swing := sin(_clock * 10) * 0.6 if velocity.length() > 0.1 else 0.0
	for i in 4:  # arm, leg, arm, leg
		_limbs[i].rotation.x = swing * (1 if i in [0, 3] else -1)
	if working:
		_limbs[2].rotation.x = 1.9 + sin(_clock * 12) * 0.5
