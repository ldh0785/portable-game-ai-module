-- A shopkeeper for Minetest Game. The AI only talks and remembers. Prices, stock and every trade
-- are this file's own, so nothing the model says can move an item.
--
--     /shopkeeper          put a shopkeeper where you stand (needs the "server" privilege)
--     talk within 5 nodes  the shopkeeper answers in chat and in a bubble
--     right-click          the shop window
--     /remember yes|no     settle a new detail by command (with --save talk, just answer her)
--     /remember list       what is remembered; /remember forget <name> deletes one
local ai = game_ai_live
local KO = core.settings:get("game_ai_shop.language") == "ko"
local function T(ko, en) return KO and ko or en end

-- Change these for your server. count items for price coins; stock is how many times it can be sold.
local COIN = "default:gold_lump"
local COIN_NAME = T("금덩이", "gold lump")
local GOODS = {
	{item = "default:torch", name = T("횃불", "torches"), count = 4, price = 1, stock = 20},
	{item = "farming:bread", name = T("빵", "bread"), count = 1, price = 2, stock = 5},
	{item = "default:sword_steel", name = T("강철 검", "steel sword"), count = 1, price = 6, stock = 1},
}
local NAME = T("마라", "Mara")
local PERSONA = {
	language = T("ko", "en"),
	voice = T("마라(잡화점 주인). 손님에게 짧은 한 문장으로 답한다. 성격: 눈치 빠르고 넉살 좋다. 말투: '아이고'를 달고 사는 시장 아주머니 존댓말",
		"Mara, who keeps the general store. Answers customers in one short sentence. Quick-witted and warm, " ..
		"talks like a market trader and says 'love' a lot"),
	lines = {T("아이고, 어서 오세요!", "Come in, love, come in!")},
	fallback = T("아이고, 그건 저도 모르겠네요.", "Couldn't tell you, love."),
}
local FIELDS = KO and {"고향", "직업", "좋아하는 음식"} or {"hometown", "job", "favorite food"}

local REACH = 5
local storage = core.get_mod_storage()
local keepers = {}  -- object = true
local asked = {}    -- player = {object, token, label, needs_value}

local function left(goods)
	local n = storage:get_string("stock:" .. goods.item)
	return n == "" and goods.stock or tonumber(n)
end

-- Built for every line, so the shopkeeper always speaks of the real price and stock. Keep one kind
-- of number in a sentence: with "4 for 1 gold lump, 19 left" the model mixes the three up. The
-- number left is in the shop window.
local function facts()
	local out = {}
	for _, g in ipairs(GOODS) do
		if core.registered_items[g.item] then
			local many = left(g) > 0
			out[T(g.name .. " 얼마예요?", "How much for " .. g.name .. "?")] = many
				and T(("%s 값은 %d개에 %s %d개예요. 재고가 있어서 살 수 있어요."):format(g.name, g.count, COIN_NAME, g.price),
					("The price of %d %s is %d %s. In stock."):format(g.count, g.name, g.price, COIN_NAME))
				or T("지금 " .. g.name .. " 품절이에요.", g.name .. " sold out.")
		end
	end
	out[T("물건은 어떻게 사요?", "How do I buy something?")] =
		T("물건을 사려면 저를 오른쪽 클릭해서 가게 창을 여세요.", "To buy something, right-click me and the shop window opens.")
	return out
end

local function say(player_name, text)
	core.chat_send_player(player_name, "<" .. NAME .. "> " .. text)
end

local function note(player_name, ko, en)
	core.chat_send_player(player_name, "* " .. T(ko, en))
end

local function near(player)
	local best, distance
	for object in pairs(keepers) do
		local pos = object:get_pos()
		local d = pos and vector.distance(pos, player:get_pos())
		if d and d <= REACH and (not best or d < distance) then best, distance = object, d end
	end
	return best
end

local function on_done(object, player_name, result)
	say(player_name, result.answer)
	local memory = result.memory
	-- With --save talk she has just asked in her own words, and the player simply answers in chat.
	if not memory or memory.saved or not memory.token or result.ask then return end
	asked[player_name] = {object = object, token = memory.token, label = memory.label, needs_value = memory.value == ""}
	if memory.value == "" then
		note(player_name, ("%s: 바뀌었나요? /remember yes <새 값> 또는 /remember no"):format(memory.label),
			("Has your %s changed? /remember yes <new value> or /remember no"):format(memory.label))
	else
		note(player_name, ("%s: %s - 기억해 둘까요? /remember yes 또는 /remember no"):format(memory.label, memory.value),
			("%s: %s - remember this? /remember yes or /remember no"):format(memory.label, memory.value))
	end
end

core.register_entity("game_ai_shop:keeper", {
	initial_properties = {
		visual = "mesh", mesh = "character.b3d", textures = {"character.png"},  -- from Minetest Game's player_api
		collisionbox = {-0.3, 0, -0.3, 0.3, 1.7, 0.3}, physical = true, nametag = NAME,
	},
	on_activate = function(self)
		self.object:set_armor_groups({immortal = 1})
		self.object:set_animation({x = 0, y = 79}, 30)  -- standing
		keepers[self.object] = true
		ai.register(self.object, {
			radius = REACH,
			request = function(player_name)
				return {world = "main", player = player_name, speaker = "shopkeeper", zone = "shop",
					persona = PERSONA, opening = PERSONA.lines[1], fields = FIELDS, facts = facts()}
			end,
			on_done = on_done,
			on_error = function(_, player_name, code)
				core.log("warning", "[game_ai_shop] " .. code)
				say(player_name, PERSONA.fallback)  -- the shop window works without the AI server
			end,
		})
	end,
	on_deactivate = function(self)
		keepers[self.object] = nil
		ai.unregister(self.object)
	end,
	on_rightclick = function(_, player)
		local rows = {"formspec_version[4]size[11," .. (#GOODS * 1.2 + 1.6) .. "]label[0.5,0.7;" .. core.formspec_escape(NAME) .. "]"}
		for i, g in ipairs(GOODS) do
			if core.registered_items[g.item] then
				local y = i * 1.2
				rows[#rows + 1] = ("item_image[0.5,%f;0.9,0.9;%s]label[1.7,%f;%s]button[8.5,%f;2,0.9;buy_%d;%s]"):format(
					y, g.item, y + 0.45, core.formspec_escape(("%s x%d - %d %s (%d)"):format(g.name, g.count, g.price, COIN_NAME, left(g))),
					y, i, T("사기", "Buy"))
			end
		end
		core.show_formspec(player:get_player_name(), "game_ai_shop:shop", table.concat(rows))
	end,
})

-- The client may send any fields at any time, so distance, stock, money and room are checked here.
core.register_on_player_receive_fields(function(player, form, fields)
	if form ~= "game_ai_shop:shop" then return end
	local name = player:get_player_name()
	for i, g in ipairs(GOODS) do
		if fields["buy_" .. i] and core.registered_items[g.item] then
			local bag, pay = player:get_inventory(), ItemStack(COIN .. " " .. g.price)
			local goods = ItemStack(g.item .. " " .. g.count)
			if not near(player) then
				note(name, "너무 멀어요.", "Too far away.")
			elseif left(g) < 1 then
				note(name, "다 팔렸어요.", "Sold out.")
			elseif not bag:contains_item("main", pay) then
				note(name, COIN_NAME .. " 수가 모자라요.", "Not enough " .. COIN_NAME .. ".")
			elseif not bag:room_for_item("main", goods) then
				note(name, "가방이 가득 찼어요.", "No room in your inventory.")
			else
				bag:remove_item("main", pay)
				bag:add_item("main", goods)
				storage:set_string("stock:" .. g.item, tostring(left(g) - 1))
				note(name, ("%s %d개를 샀어요."):format(g.name, g.count), ("Bought %d %s."):format(g.count, g.name))
			end
			return true
		end
	end
	return true
end)

core.register_on_chat_message(function(player_name, text)
	local player = core.get_player_by_name(player_name)
	local object = player and near(player)
	if object then ai.talk(object, player_name, text) end
	-- Returning nothing leaves the line in the public chat as usual.
end)

core.register_chatcommand("remember", {
	params = "yes [value] | no | list | forget <name>",
	description = T("가게 주인이 기억할 것을 정한다", "Decide what the shopkeeper remembers"),
	func = function(player_name, param)
		local player = core.get_player_by_name(player_name)
		local op, rest = param:match("^(%S+)%s*(.-)%s*$")
		local wait = asked[player_name]
		local object = wait and wait.object:get_pos() and wait.object or player and near(player)
		if not object then return false, T("가게 주인 가까이에서 해 주세요.", "Stand near the shopkeeper.") end
		local args = {}
		if op == "yes" or op == "no" then
			if not wait then return false, T("정할 것이 없어요.", "Nothing to decide.") end
			if op == "yes" and wait.needs_value and rest == "" then
				return false, T("새 값을 함께 적어 주세요: /remember yes <새 값>", "Add the new value: /remember yes <new value>")
			end
			args = {token = wait.token, value = op == "yes" and rest ~= "" and rest or nil}
		elseif op == "forget" and rest ~= "" then
			args.label = rest
		elseif op ~= "list" then
			return false, "/remember yes [value] | no | list | forget <name>"
		end
		ai.memory(object, player_name, ({yes = "approve", no = "reject"})[op] or op, args, function(reply)
			if not reply.ok then
				return note(player_name, "처리하지 못했어요 (" .. tostring(reply.code) .. ").", "That did not work (" .. tostring(reply.code) .. ").")
			end
			if wait and asked[player_name] == wait and (op == "yes" or op == "no") then asked[player_name] = nil end
			local kept = {}
			for _, row in ipairs(reply.result.saved) do kept[#kept + 1] = row.label .. " = " .. row.value end
			local all = #kept > 0 and table.concat(kept, ", ") or "-"
			note(player_name, "기억하는 것: " .. all, "Remembered: " .. all)
		end)
		return true
	end,
})

core.register_on_leaveplayer(function(player) asked[player:get_player_name()] = nil end)

core.register_chatcommand("shopkeeper", {
	description = T("서 있는 곳에 가게 주인을 세운다", "Put a shopkeeper where you stand"), privs = {server = true},
	func = function(player_name)
		local player = core.get_player_by_name(player_name)
		if not player then return false end
		return core.add_entity(player:get_pos(), "game_ai_shop:keeper") ~= nil
	end,
})
