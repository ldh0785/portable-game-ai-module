-- Two villagers for Minetest Game that act by the rules in village.*.json and take orders in chat.
--
--     /behavior_village    put the guard and the villager near you (needs the "server" privilege)
--     "grab some apples"   say it near your guard: he does it once
--     "from now on ..."    say what to do when he is free: he keeps it in mind
--     "enough apples"     he asks whether to stop
--     /slime               send a slime (needs the "server" privilege)
--
-- Twice a second the game (1) tells the module what it sees and what each NPC can do right now,
-- (2) gets one of those actions back, (3) checks that nothing changed meanwhile, and (4) does it.
-- That part needs no AI model. A model only reads what players say.
local http = core.request_http_api()  -- secure.http_mods = game_ai_behavior
if not http then
	core.log("error", "[game_ai_behavior] add secure.http_mods = game_ai_behavior to the server settings")
	return
end
local URL = core.settings:get("game_ai_behavior.url") or "http://127.0.0.1:18770"
local KO = core.settings:get("game_ai_behavior.language") == "ko"
local function T(ko, en) return KO and ko or en end
local WORDS = {
	rest = T("쉬기", "rest"), chat = T("안녕하세요!", "Hello there!"), retreat = T("도망", "run away"),
	return_home = T("돌아가기", "go back"), follow = T("따라가기", "follow"), fight = T("싸우기", "fight"),
	recover = T("물약", "potion"), farm = T("사과 따기", "pick apples"),
	store = T("상자에 넣기", "fill the chest"),
}

local village = {npcs = {}, on_decision = nil, on_line = nil}  -- on_decision(npc, asked, answer, done), on_line(npc, text, answer) for logs
game_ai_behavior = village
local slime  -- the only enemy

-- What the owner may tell the guard to do. "stop" ends any order. The first words say what it is, the
-- others are hints: words your players use for it.
local ORDERS = {
	farm = T({"사과 따 오기", "과일", "배고파"}, {"pick apples", "fruit", "hungry"}),
	fight = T({"근처의 적과 싸우기", "슬라임", "몬스터"}, {"fight the enemy nearby", "slime", "monster"}),
	follow = T("플레이어 따라가기", "follow the player"), rest = T("제자리에서 기다리기", "wait here"),
	stop = T({"하던 일 그만두기", "멈추기", "그만 따라가기"}, {"stop the current task", "halt", "stop following"}),
}
-- What the owner may ask for from now on. The names are actions, or rules in village.*.json.
local ROUTINES = {farm = T("한가할 때 사과 따기", "pick apples when free")}

local function post(path, data, done, timeout)
	http.fetch({url = URL .. path, method = "POST", data = core.write_json(data), timeout = timeout,
		extra_headers = {"Content-Type: application/json"}}, function(reply)
		local answer = reply.code == 200 and core.parse_json(reply.data)
		if not answer then core.log("warning", "[game_ai_behavior] " .. path .. " " .. reply.code .. " " .. reply.data) end
		done(answer)
	end)
end

local function distance(a, b)
	local p, q = a and a:get_pos(), b and b:get_pos()
	return p and q and vector.distance(p, q) or 999
end

local function animate(self, name)
	if self.pose == name then return end
	self.pose = name
	local range = ({stand = {x = 0, y = 79}, walk = {x = 168, y = 187}, work = {x = 189, y = 198}})[name]
	self.object:set_animation(range, 30)
end

-- Walks toward a point. Returns true on arrival.
local function walk(self, target, speed, reach)
	local pos = self.object:get_pos()
	local way = vector.new(target.x - pos.x, 0, target.z - pos.z)
	local arrived = vector.length(way) <= (reach or 0.4)
	if not arrived then self.object:set_yaw(core.dir_to_yaw(way)) end
	local v = arrived and vector.zero() or vector.multiply(vector.normalize(way), speed)
	self.object:set_velocity({x = v.x, y = self.object:get_velocity().y, z = v.z})
	animate(self, arrived and "stand" or "walk")
	return arrived
end

-- Stands still and looks at its owner.
local function stand(self)
	walk(self, self.object:get_pos(), 0)
	self.object:set_yaw(core.dir_to_yaw(vector.direction(self.object:get_pos(), self.owner:get_pos())))
end

local BASKET = 5  -- how many apples it holds

-- What the NPC can do right now. The module can only pick from this list.
local function options(self)
	local list = {{id = "rest", kind = "rest"}}
	local function add(kind, target) list[#list + 1] = {id = kind, kind = kind, target = target} end
	if self.role == "guard" then
		if distance(self.object, self.owner) > 2 or self.command == "follow" then add("follow", self.owner:get_player_name()) end
		if slime then add("fight") end
		if self.potions > 0 and self.hp < 100 then add("recover") end
		if self.apples < BASKET then add("farm") end
		if self.apples > 0 then add("store") end  -- this game's own action, see "game" in village.*.json
	else
		add("chat")
		if slime then add("retreat") end
		if vector.distance(self.object:get_pos(), self.home) > 1 then add("return_home") end
	end
	return list
end

-- How the game does each action. Runs every step until the next decision.
local ACT = {
	rest = stand,
	chat = stand,  -- the greeting is over its head, see WORDS
	follow = function(self) walk(self, self.owner:get_pos(), 4, 2.5) end,
	return_home = function(self) walk(self, self.home, 2) end,
	retreat = function(self) walk(self, self.shelter, 4) end,
	fight = function(self, dt)
		if not slime or not walk(self, slime:get_pos(), 3.5, 1.6) then return end
		animate(self, "work")
		slime:get_luaentity():hurt(dt * 13)
	end,
	recover = function(self, dt)  -- step back and drink
		if slime and distance(self.object, slime) < 4 then
			local away = vector.direction(slime:get_pos(), self.object:get_pos())
			walk(self, vector.add(self.object:get_pos(), vector.multiply(away, 3)), 3.5)
		else
			walk(self, self.object:get_pos(), 0)
		end
		self.drink = (self.drink or 0) + dt
		if self.drink > 1.2 then
			self.drink, self.potions, self.hp = 0, self.potions - 1, math.min(100, self.hp + 70)
			self:changed()
		end
	end,
	farm = function(self, dt)
		if not walk(self, self.tree, 3, 1) then return end
		animate(self, "work")
		self.pick = (self.pick or 0) + dt
		if self.pick > 1 then
			self.pick, self.apples = 0, self.apples + 1
			self.left = self.left - 1
			if self.command == "farm" and self.left <= 0 then self.command = "" end  -- the order is done
			self:changed()
		end
	end,
	store = function(self)
		if not walk(self, self.home, 3) then return end
		self.chest, self.apples = self.chest + self.apples, 0
		self:changed()
	end,
}

local function ask(self)
	local near = 999
	for _, player in ipairs(core.get_connected_players()) do near = math.min(near, distance(self.object, player)) end
	local state = {hp = self.hp / 100, danger = self.role ~= "guard" and slime ~= nil}
	if self.role == "guard" then
		state.owner, state.issuer = self.owner:get_player_name(), self.owner:get_player_name()
		state.distance, state.command = distance(self.object, self.owner), self.command
	end
	local asked = {npc = self.role, revision = self.revision, now = os.time(), state = state,
		signals = {near = near, enemy = slime ~= nil, basket = self.apples}, options = options(self), last_used = self.last_used,
		routines = self.routines}
	self.waiting = true
	post("/act", asked, function(answer)
		self.waiting = false
		if not answer or not self.object:get_pos() then return end  -- without an answer it keeps doing what it did
		-- The game has the last word: the world may have changed while the question was out.
		local done = false
		if answer.revision == self.revision then
			for _, option in ipairs(options(self)) do done = done or option.id == answer.action end
		end
		if done then
			self.action = answer.action
			if answer.rule then self.last_used[answer.rule] = asked.now end
			if answer.action == "chat" then self.clock = -2 end  -- time to read it
			self:label()
		end
		if village.on_decision then village.on_decision(self, asked, answer, done) end
	end, 2)
end

function village.order(guard, order)
	guard.command = order ~= "stop" and order or ""
	guard.left = 3  -- apples to pick for one order
	guard:changed()
end

-- Who a line is for: the one it names, else the one this player last spoke to, else the nearest.
local last = {}
function village.listener(player, text)
	local name, best, best_score = player:get_player_name(), nil, 0
	for role, npc in pairs(village.npcs) do
		local far = distance(player, npc.object)
		if far <= 14 then
			local score = (text:lower():find(npc.name:lower(), 1, true) and 200 or 0) + (last[name] == role and 100 or 0) + 20 - far
			if score > best_score then best, best_score = npc, score end
		end
	end
	if best and text ~= "" then last[name] = best.role end
	return best
end

-- What a player says near an NPC. Only the guard's owner can give orders, so only their lines carry them.
function village.say(player, text, npc)
	local self = npc or village.listener(player, text)
	local mine = self and self.role == "guard" and self.owner:get_player_name() == player:get_player_name()
	if not self or text == "" and not mine then return end
	local said = {npc = self.role, player = player:get_player_name(), text = text}
	if mine then said.orders, said.routines = ORDERS, ROUTINES end
	post("/say", said, function(answer)
		if not answer or not self.object:get_pos() then return end
		if answer.line ~= "" then
			core.chat_send_all("<" .. self.name .. "> " .. answer.line)
			self.line, self.line_until = answer.line, core.get_us_time() + 5e6
			self:label()
		end
		if mine then
			local kept = answer.routines or {}
			if table.indexof(self.routines, self.command) > 0 and table.indexof(kept, self.command) < 1 then
				self.command = ""  -- called off for good: stop doing it now too
			end
			self.routines = kept
			if ORDERS[answer.order or ""] then village.order(self, answer.order) end
			self:changed()
		end
		if village.on_line then village.on_line(self, text, answer) end
	end, 30)
end
core.register_on_chat_message(function(name, text)
	local player = core.get_player_by_name(name)
	if player and text:sub(1, 1) ~= "/" then village.say(player, text) end
end)

core.register_entity("game_ai_behavior:npc", {
	initial_properties = {
		visual = "mesh", mesh = "character.b3d", textures = {"character.png"}, physical = true,
		collide_with_objects = false, collisionbox = {-0.3, 0, -0.3, 0.3, 1.7, 0.3}, static_save = false,
	},
	on_activate = function(self) self.object:set_armor_groups({immortal = 1}) end,
	begin = function(self, role, owner, place)
		self.role, self.owner, self.home = role, owner, self.object:get_pos()
		self.tree, self.shelter = place.tree, place.shelter
		self.name = role == "guard" and T("로크", "Rook") or T("리나", "Lina")
		self.hp, self.potions, self.apples, self.chest, self.left, self.command = 100, 1, 0, 0, 0, ""
		self.revision, self.last_used, self.action, self.clock, self.routines = 1, {}, "rest", 0, {}
		self.object:set_properties({textures = {"character.png^[multiply:" .. (role == "guard" and "#9db8ff" or "#ffc0b0")}})
		self.object:set_acceleration({x = 0, y = -9.8, z = 0})
		village.npcs[role] = self
		self:label()
		if role == "guard" then village.say(owner, "", self) end  -- what this player asked for on another day
	end,
	changed = function(self) self.revision = self.revision + 1 end,  -- answers to older questions are dropped
	label = function(self)
		local line = self.line and core.get_us_time() < self.line_until and "\n" .. self.line or ""
		self.object:set_nametag_attributes({text = self.name .. " - " .. WORDS[self.action] .. line})
	end,
	on_step = function(self, dt)
		if not self.role then return end
		if self.owner and not self.owner:get_pos() then return self.object:remove() end
		ACT[self.action](self, dt)
		self.clock = self.clock + dt
		if self.clock >= 0.5 and not self.waiting then self.clock = 0 ask(self) end
	end,
	on_deactivate = function(self) if village.npcs[self.role] == self then village.npcs[self.role] = nil end end,
})

core.register_entity("game_ai_behavior:slime", {
	initial_properties = {
		visual = "cube", visual_size = {x = 0.9, y = 0.9}, physical = true, collide_with_objects = false,
		collisionbox = {-0.45, -0.45, -0.45, 0.45, 0.45, 0.45}, static_save = false, nametag = T("슬라임", "Slime"),
		textures = {"[fill:16x16:#4fae4a", "[fill:16x16:#4fae4a", "[fill:16x16:#5cc257", "[fill:16x16:#5cc257",
			"[fill:16x16:#5cc257^[fill:3x4:3,5:#173016^[fill:3x4:10,5:#173016", "[fill:16x16:#5cc257"},
	},
	on_activate = function(self)
		self.object:set_armor_groups({immortal = 1})
		self.object:set_acceleration({x = 0, y = -9.8, z = 0})
		self.hp, slime = 100, self.object
		for _, npc in pairs(village.npcs) do npc:changed() end
	end,
	hurt = function(self, amount)
		self.hp = self.hp - amount
		if self.hp <= 0 then self.object:remove() end
	end,
	on_step = function(self, dt)
		local guard = village.npcs.guard
		if not guard then return end
		local here, there = self.object:get_pos(), guard.object:get_pos()
		local way = vector.new(there.x - here.x, 0, there.z - here.z)
		local close = vector.length(way) < 1.7
		if close then guard.hp = math.max(1, guard.hp - dt * 13) end
		local v = close and vector.zero() or vector.multiply(vector.normalize(way), 2)
		self.object:set_yaw(core.dir_to_yaw(way))
		self.object:set_velocity({x = v.x, y = self.object:get_velocity().y, z = v.z})
	end,
	on_deactivate = function(self)
		if slime ~= self.object then return end
		slime = nil
		for _, npc in pairs(village.npcs) do
			if npc.command == "fight" then npc.command = "" end
			npc:changed()
		end
	end,
})

function village.start(player, pos)
	for _, npc in pairs(village.npcs) do npc.object:remove() end
	local place = {tree = vector.add(pos, {x = 5, y = 0, z = 1}), shelter = vector.add(pos, {x = -6, y = 0, z = 4})}
	for role, x in pairs({guard = 1.5, villager = -2.5}) do
		core.add_entity(vector.add(pos, {x = x, y = 0, z = 0}), "game_ai_behavior:npc"):get_luaentity():begin(role, player, place)
	end
end

core.register_chatcommand("behavior_village", {privs = {server = true}, func = function(name)
	local player = core.get_player_by_name(name)
	if player then village.start(player, vector.add(player:get_pos(), {x = 0, y = 0.5, z = 4})) end
	return player ~= nil
end})
core.register_chatcommand("slime", {privs = {server = true}, func = function(name)
	local guard = village.npcs.guard
	if slime or not guard then return false end
	return core.add_entity(vector.add(guard.object:get_pos(), {x = -6, y = 1, z = 2}), "game_ai_behavior:slime") ~= nil
end})
