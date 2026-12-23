-- NPC talk through `python -m game_ai.web` for Luanti. Put this folder in worldmods and add
--     secure.http_mods = game_ai_live
-- to minetest.conf. Luanti's HTTP API returns a reply only when it is complete, so this mod
-- starts the thinking state itself, the moment the player speaks.
--
--     game_ai_live.register(object, {
--         request = function(player_name, text) return {world=..., player=player_name, speaker=..., persona={...}} end,
--         radius = 8,                                  -- warm up when a player comes this close
--         on_thinking_start = function(object, player_name) end,   -- e.g. a nodding animation
--         on_thinking_end = function(object, player_name) end,
--         on_done = function(object, player_name, result) end,     -- result.answer, status,
--                                                      action (check it again before running it)
--         on_error = function(object, player_name, code) end,
--         bubble = false,                              -- no "..." and line above the NPC's head
--     })
--     game_ai_live.talk(object, player_name, text)
-- With --fields on the server, result.memory holds a new detail the player told (label, value,
-- saved, token). Approve it, or list and delete what is kept (approve, reject, forget, reset, list):
--     game_ai_live.memory(object, player_name, "approve", {token = result.memory.token}, function(reply) end)
local http = assert(core.request_http_api(), "add game_ai_live to secure.http_mods")
local url = core.settings:get("game_ai_live.url") or "http://127.0.0.1:8766"
local seconds = tonumber(core.settings:get("game_ai_live.bubble_seconds")) or 6
local live = {url = url}
game_ai_live = live
local npcs = {}

local function post(path, body, done)
	http.fetch({url = live.url .. path, method = "POST", data = core.write_json(body),
		extra_headers = {"Content-Type: application/json"}, timeout = 35}, function(r)
		local reply = r.succeeded and core.parse_json(r.data) or nil
		done(type(reply) == "table" and reply or {ok = false, code = "unreachable"})
	end)
end

local function bubble(npc, text)
	if npc.def.bubble == false then return end
	npc.object:set_properties({nametag = text == "" and npc.name or npc.name .. "\n" .. text})
end

function live.register(object, def)
	npcs[object] = {object = object, def = def, name = object:get_properties().nametag or "",
		near = {}, turn = 0}
end

function live.unregister(object)
	npcs[object] = nil
end

local function call(npc, name, ...)
	local f = npc.def[name]
	if f then f(npc.object, ...) end
end

local function stop_thinking(npc)
	local player = npc.thinking
	if player then
		npc.thinking = nil
		bubble(npc, "")
		call(npc, "on_thinking_end", player)
	end
end

-- One bubble per NPC. A newer line takes it over; the older line still reaches on_done, with
-- result.current = false, for example to send it as chat to its player.
function live.talk(object, player_name, text)
	local npc = npcs[object]
	if not npc or not object:get_pos() then return false end
	stop_thinking(npc)
	npc.turn, npc.clear = npc.turn + 1, nil
	local turn = npc.turn
	npc.thinking, npc.dots, npc.last_dots = player_name, 0, nil
	call(npc, "on_thinking_start", player_name)
	local request = npc.def.request(player_name, text)
	request.text, request.stream = text, false
	post("/talk", request, function(reply)
		if npcs[object] ~= npc or not object:get_pos() then return end
		local current = npc.turn == turn
		if current then stop_thinking(npc) end
		if not reply.ok then
			return call(npc, "on_error", player_name, reply.code)
		end
		local result = reply.result
		if not result or not result.answer then return end
		result.current = current
		if current then
			bubble(npc, result.answer)
			npc.clear = seconds
		end
		call(npc, "on_done", player_name, result)
	end)
	return true
end

function live.memory(object, player_name, op, args, done)
	local npc = npcs[object]
	if not npc then return false end
	local request = npc.def.request(player_name, "")
	for k, v in pairs(args or {}) do request[k] = v end
	request.op = op
	post("/memory", request, done or function() end)
	return true
end

local timer = 0
core.register_globalstep(function(dt)
	timer = timer + dt
	local scan = timer >= 0.5
	if scan then timer = 0 end
	for object, npc in pairs(npcs) do
		local pos = object:get_pos()
		if not pos then
			npcs[object] = nil
		else
			if npc.thinking then
				local dots = math.floor(npc.dots * 3) % 3 + 1
				npc.dots = npc.dots + dt
				if dots ~= npc.last_dots then
					npc.last_dots = dots
					bubble(npc, ("."):rep(dots))
				end
			end
			if npc.clear then
				npc.clear = npc.clear - dt
				if npc.clear <= 0 then
					npc.clear = nil
					bubble(npc, "")
				end
			end
			if scan and npc.def.radius then
				for _, player in ipairs(core.get_connected_players()) do
					local name = player:get_player_name()
					local near = vector.distance(pos, player:get_pos()) <= npc.def.radius
					if not near then
						npc.near[name] = nil
					elseif not npc.near[name] then
						npc.near[name] = true
						post("/warmup", npc.def.request(name, ""), function(reply)
							-- Someone else is waiting for a line, or the server is not up yet. Try again on a later scan.
							if reply.code == "unreachable" or reply.ok and reply.result.status == "busy" then
								npc.near[name] = nil
							end
						end)
					end
				end
			end
		end
	end
end)
