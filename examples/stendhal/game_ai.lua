-- Free talk and memory for the people of Stendhal. Copy this file to data/script/region/ of the
-- Stendhal server and start the server with
--     -Dgame_ai.language=en          (or ko)
--     -Dgame_ai.url=127.0.0.1:8766   (where `python -m game_ai.web` listens)
--
-- Nobody loses a line, shop or quest: the game's own script is always asked first, and only what it
-- has no answer for comes here. The AI only talks. It cannot move an item or finish a quest.
local System = luajava.bindClass("java.lang.System")
local KO = System:getProperty("game_ai.language", "en") == "ko"
local HOST, PORT = System:getProperty("game_ai.url", "127.0.0.1:8766"):match("^(.-):(%d+)$")
local function T(ko, en) return KO and ko or en end

-- Change these for your server. `shop` is the name of a shop in the game's shops.xml: prices are read
-- from there for every line. `facts` are questions with true answers.
local FIELDS = KO and {"고향", "직업", "좋아하는 음식"} or {"hometown", "job", "favorite food"}
local PEOPLE = {
	["Margaret"] = {
		shop = "food&drinks",
		voice = T("마거릿(셈오스 선술집 종업원). 손님에게 짧은 한 문장으로 답한다. 성격: 정 많고 수다스럽다. 말투: '어머'를 자주 붙이는 살가운 해요체 존댓말",
			"Margaret, barmaid of the Semos tavern. Answers in one short sentence. Warm and chatty, calls everyone 'dear'"),
		line = T("어머, 어서 와요! 편한 데 앉아요.", "Come in, dear, sit wherever you like!"),
		fallback = T("어머, 그건 저도 잘 모르겠어요.", "Oh dear, that I couldn't tell you."),
	},
	["Hayunn Naratha"] = {
		voice = T("하윤(은퇴한 노병, 새내기 모험가를 가르친다). 짧은 한 문장으로 답한다. 성격: 무뚝뚝하지만 속정이 있다. 말투: '~다', '~해라'로 끊는 군인식 반말",
			"Hayunn, a retired soldier who trains newcomers. Answers in one short sentence. Gruff but caring, clipped barracks speech, calls people 'recruit'"),
		line = T("왔나. 검은 챙겼겠지.", "You're here, recruit. Sword on your belt, I hope."),
		fallback = T("그건 나도 모른다.", "No idea, recruit."),
	},
	["Monogenes"] = {
		voice = T("모노게네스(셈오스 광장의 아주 늙은 노인). 짧은 한 문장으로 답한다. 성격: 심술궂고 장난을 좋아한다. 말투: '~구먼', '~하누' 하는 노인 반말에 '히히히' 웃음을 섞는다",
			"Monogenes, a very old man on the Semos plaza. Answers in one short sentence. Cranky and mischievous, cackles 'hee hee hee'"),
		line = T("히히히, 또 길 잃은 녀석이 왔구먼.", "Hee hee hee, another lost one."),
		fallback = T("히히히, 난들 아누.", "Hee hee, how should I know?"),
	},
	["Io Flotto"] = {
		voice = T("이오(셈오스 신전의 초능력 수행자). 짧은 한 문장으로 답한다. 성격: 몽롱하고 신비로운 척한다. 말투: '…'으로 뜸을 들이는 나긋한 하십시오체 존댓말",
			"Io, a telepath meditating in the Semos temple. Answers in one short sentence. Dreamy and mysterious, trails off with '...', speaks as if she had read your mind"),
		line = T("…오실 줄 알고 있었습니다.", "...I sensed you would come."),
		fallback = T("…그것은 아직 보이지 않습니다.", "...that is still hidden from me."),
	},
}
-- Names of goods in Korean. The game itself is in English, so buying stays "buy beer".
local KO_ITEMS = {beer = "맥주", wine = "와인", flask = "빈 병", cheese = "치즈", apple = "사과", carrot = "당근", meat = "고기", ham = "햄"}
local KO_HELLO = {"안녕", "저기요", "실례", "반가", "계세요", "여보세요"}

local ASKED = ConversationStates.INFORMATION_10  -- must be unused by the people above
local TURNS = 120      -- 300 ms each: give up on a reply after 36 seconds
-- Java 17 and later only lets scripts at public classes, so lists are copied into one.
local GOODBYE = luajava.newInstance("java.util.ArrayList", ConversationPhrases.GOODBYE_MESSAGES)
local ShopsList = luajava.bindClass("games.stendhal.server.entity.npc.shop.ShopsList")
local JSONValue = luajava.bindClass("org.json.simple.JSONValue")
local before = {}      -- the state an NPC was in before it asked something
local waiting = {}     -- requests in flight

-- Stendhal replaces table.concat with something else.
local function join(list, sep)
	local s = ""
	for i, v in ipairs(list) do s = s .. (i > 1 and sep or "") .. v end
	return s
end

local function json(v)
	if type(v) == "string" then
		return '"' .. v:gsub('[%c"\\]', function(c) return ("\\u%04x"):format(c:byte()) end) .. '"'
	elseif type(v) ~= "table" then
		return tostring(v)
	end
	local out = {}
	if v[1] ~= nil then
		for i, x in ipairs(v) do out[i] = json(x) end
		return "[" .. join(out, ",") .. "]"
	end
	for k, x in pairs(v) do out[#out + 1] = json(k) .. ":" .. json(x) end
	return "{" .. join(out, ",") .. "}"
end

-- The game turn must never wait for the model: send now, look for the reply once a turn.
local function post(path, body, done)
	local ok, call = pcall(function()
		local socket = luajava.newInstance("java.net.Socket")
		socket:connect(luajava.newInstance("java.net.InetSocketAddress", HOST, tonumber(PORT)), 200)
		socket:setSoTimeout(1000)
		local data = json(body)  -- Lua strings are UTF-8 bytes here, so # is the length to send
		local out = luajava.newInstance("java.io.OutputStreamWriter", socket:getOutputStream(), "UTF-8")
		out:write("POST " .. path .. " HTTP/1.0\r\nHost: " .. HOST .. ":" .. PORT ..
			"\r\nContent-Type: application/json\r\nContent-Length: " .. #data .. "\r\n\r\n" .. data)
		out:flush()
		return {socket = socket, input = luajava.newInstance("java.io.DataInputStream", socket:getInputStream()), turns = 0, done = done}
	end)
	if ok then waiting[#waiting + 1] = call else logger:warn("game_ai: " .. tostring(call)); done(nil) end
end

local function poll()
	game:runAfter(1, poll)
	local calls = waiting
	waiting = {}
	for _, call in ipairs(calls) do
		call.turns = call.turns + 1
		local ok, reply = pcall(function()
			if call.input:available() > 0 then
				local all = luajava.newInstance("java.util.Scanner", call.input, "UTF-8"):useDelimiter("\\A"):next()
				return JSONValue:parse(all:match("\r\n\r\n(.*)$"))
			end
			return call.turns > TURNS and "late" or nil
		end)
		if ok and reply == nil then
			waiting[#waiting + 1] = call
		else
			pcall(function() call.socket:close() end)
			if not ok or reply == "late" then
				logger:warn("game_ai: " .. tostring(reply))
				reply = nil
			end
			local fine, problem = pcall(call.done, reply)
			if not fine then logger:warn("game_ai: " .. tostring(problem)) end
		end
	end
end

local function facts(person)
	local out = {}
	for question, answer in pairs(person.facts or {}) do out[question] = answer end
	local shop = person.shop and ShopsList:get():get(person.shop, ShopType.ITEM_SELL)
	if shop then
		local items = luajava.newInstance("java.util.ArrayList", shop:keySet())
		for i = 0, items:size() - 1 do
			local item = items:get(i)
			local name, price = T(KO_ITEMS[item] or item, item), shop:getPrice(item)
			out[T(name .. " 얼마예요?", "How much is the " .. name .. "?")] =
				T(("%s 값은 하나에 %d골드예요."):format(name, price), ("One %s costs %d gold."):format(name, price))
		end
		out[T("물건은 어떻게 사요?", "How do I buy something?")] =
			T("저에게 buy beer 처럼 말하면 살 수 있어요.", 'To buy, just tell me what you want, like "buy beer".')
	end
	return out
end

local function talk(npc, player, text)
	local person = PEOPLE[npc:getName()]
	local request = {
		world = "stendhal", player = player:getName(), speaker = npc:getName(), zone = npc:getZone():getName(), text = text, stream = false,
		persona = {language = T("ko", "en"), voice = person.voice, lines = {person.line}, fallback = person.fallback},
		opening = person.line, fields = FIELDS, facts = facts(person),
	}
	post("/talk", request, function(reply)
		local result = reply and reply:get("ok") and reply:get("result")
		if reply and reply:get("ok") and not result then return end  -- a newer line took its place
		local answer = result and result:get("answer") or person.fallback
		local attending = npc:getAttending()
		-- The player may have walked off, and somebody else may be talking now.
		if attending and attending:getName() == player:getName() then
			npc:say((answer:gsub("#", ""):gsub("^!", "")))  -- both are markup in Stendhal chat
			-- With --save talk the reply may be a question. In a state of its own, "yes" answers that
			-- question and not one from the game's script.
			local engine = npc:getEngine()
			if result and result:get("ask") and engine:getCurrentState() ~= ASKED then
				before[npc:getName()] = engine:getCurrentState()
				engine:setCurrentState(ASKED)
			end
		end
	end)
end

local function attach(name)
	local npc = singletons:getNPCList():get(name)
	if not npc then return logger:warn("game_ai: nobody is called " .. name) end
	local function answer(player, sentence) talk(npc, player, sentence:getOriginalText()) end
	-- An empty trigger for any state is tried last, after every line of the game's own script. The
	-- state stays as it was, so a quest or a sale that waits for a yes still waits for it.
	local state
	npc:add(ConversationStates.ANY, "", conditions:create(function()
		state = npc:getEngine():getCurrentState()
		return true
	end), ConversationStates.ATTENDING, nil, actions:create(function(player, sentence)
		npc:getEngine():setCurrentState(state)
		answer(player, sentence)
	end))
	npc:add(ASKED, "", conditions:create(function(_, sentence)
		return not GOODBYE:contains(sentence:getTrimmedText():lower())
	end), ConversationStates.ATTENDING, nil, actions:create(function(player, sentence)
		npc:getEngine():setCurrentState(before[npc:getName()])
		answer(player, sentence)
	end))
	if KO then  -- the game itself only knows "hi"
		npc:add(ConversationStates.IDLE, "", conditions:create(function(_, sentence)
			local text = sentence:getOriginalText()
			for _, hello in ipairs(KO_HELLO) do if text:find(hello, 1, true) then return true end end
			return false
		end), ConversationStates.ATTENDING, nil, actions:create(answer))
	end
end

game:runAfter(1, function()
	for name in pairs(PEOPLE) do attach(name) end
	poll()
	logger:info("game_ai: ready")
end)
