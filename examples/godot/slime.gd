extends Node3D
# The only enemy. It hops to the guard and hits.

var hp := 100.0
var prey: Node  # guard.gd
var _clock := 0.0
var _body := MeshInstance3D.new()

func _ready() -> void:
	_body.mesh = SphereMesh.new()
	_body.material_override = StandardMaterial3D.new()
	_body.material_override.albedo_color = Color("5cc257")
	add_child(_body)
	for side in [-1, 1]:
		var eye := MeshInstance3D.new()
		eye.mesh = SphereMesh.new()
		eye.scale = Vector3(0.12, 0.2, 0.08)
		eye.position = Vector3(0.17 * side, 0.15, -0.42)
		eye.material_override = StandardMaterial3D.new()
		eye.material_override.albedo_color = Color("173016")
		_body.add_child(eye)

func hurt(amount: float) -> void:
	hp -= amount
	if hp <= 0:
		queue_free()

func _physics_process(delta: float) -> void:
	_clock += delta
	var hop := absf(sin(_clock * 5))
	_body.scale = Vector3(1.15 - hop * 0.2, 0.7 + hop * 0.3, 1.15 - hop * 0.2)
	_body.position.y = 0.38 + hop * 0.25
	var way: Vector3 = prey.body.global_position - global_position
	way.y = 0
	rotation.y = atan2(-way.x, -way.z)
	if way.length() > 1.3:
		global_position += way.normalized() * 2.0 * delta
	else:
		prey.hit(13 * delta)
