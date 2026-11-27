local addon = {}
MurmurAddon = addon

local settingRules = {
    key = { type = "string", required = true, group = "voice", label = "Push-to-talk key" },
    mode = { type = "choice", values = { "hold", "toggle" }, group = "voice", label = "Key mode" },
    min_hold = { type = "number", min = 0, group = "voice", label = "Minimum hold (seconds)" },
    release_tail = { type = "number", min = 0, group = "voice", label = "Release tail (seconds)" },
    max_seconds = { type = "number", min = 0, exclusive = true, group = "voice",
        label = "Maximum recording length (seconds)" },
    model = { type = "string", required = true, group = "speech", label = "Whisper model" },
    language = { type = "string", group = "speech", label = "Language" },
    device = { type = "choice", values = { "auto", "cpu", "cuda" },
        group = "speech", label = "Compute device" },
    compute_type = { type = "string", required = true, group = "speech", label = "Compute type" },
    prompt = { type = "string", group = "speech", label = "Recognition hints" },
    input_device = { type = "string", group = "speech", label = "Microphone" },
    input = { type = "choice", values = { "paste", "xdotool", "type" },
        group = "chat", label = "Text input method" },
    open_key = { type = "string", required = true, group = "chat", label = "Open chat key" },
    channel = { type = "choice", values = {
        "sticky", "say", "yell", "party", "raid", "guild", "officer", "instance"
    }, group = "chat", label = "Chat channel" },
    require_wow_focus = { type = "boolean", group = "chat", label = "Only send while WoW is focused" },
    sounds = { type = "boolean", group = "feedback", label = "Sound feedback" },
    notify = { type = "choice", values = { "off", "errors", "all" },
        group = "feedback", label = "Desktop notifications" },
    library = { type = "string", group = "advanced", label = "Library file path" },
    wow_dir = { type = "string", group = "advanced", label = "WoW folder" },
    exit_with_wow = { type = "boolean", group = "advanced", label = "Exit with WoW" },
}

local symbolModes = { tight = true, open = true, close = true, loose = true }
local libraryKinds = { words = true, commands = true, symbols = true }
local librarySchema = {
    words = { label = "Vocabulary", fields = { "heard", "replacement" }, addAction = "AddVocab" },
    commands = { label = "Commands", fields = { "phrase", "command" }, addAction = "SetLibraryEntry" },
    symbols = { label = "Symbols", fields = { "phrase", "text", "mode" }, addAction = "SetLibraryEntry" },
}
local settingsOpener

local function ensureDatabase()
    if type(MurmurDB) ~= "table" then
        MurmurDB = {}
    end
    MurmurDB.schema = 1
    if type(MurmurDB.rev) ~= "number" then
        MurmurDB.rev = 0
    end
    for _, name in ipairs({ "settings", "words", "commands", "symbols" }) do
        if type(MurmurDB[name]) ~= "table" then
            MurmurDB[name] = {}
        end
    end
    return MurmurDB
end

local function bumpRevision(db)
    db.rev = db.rev + 1
end

local function copyTable(source)
    local copy = {}
    for key, value in pairs(source) do
        if type(value) == "table" then
            copy[key] = copyTable(value)
        else
            copy[key] = value
        end
    end
    return copy
end

local function validateSetting(name, value)
    local rule = settingRules[name]
    if not rule then
        return false, "unknown setting"
    end
    if rule.type == "choice" then
        if type(value) ~= "string" then
            return false, "expected text"
        end
        for _, choice in ipairs(rule.values) do
            if value == choice then
                return true
            end
        end
        return false, "unsupported value"
    end
    if type(value) ~= rule.type then
        return false, "expected " .. rule.type
    end
    if rule.required and value == "" then
        return false, "value cannot be empty"
    end
    if rule.type == "number" then
        if value ~= value or value == math.huge or value == -math.huge then
            return false, "expected a finite number"
        end
        if rule.exclusive and value <= rule.min then
            return false, "value must be greater than " .. rule.min
        end
        if not rule.exclusive and value < rule.min then
            return false, "value must be at least " .. rule.min
        end
    end
    return true
end

local function normalizePhrase(phrase)
    if type(phrase) ~= "string" then
        return nil
    end
    phrase = string.lower(string.gsub(phrase, "^%s*(.-)%s*$", "%1"))
    phrase = string.gsub(phrase, "[%s%-]+", " ")
    if phrase == "" then
        return nil
    end
    return phrase
end

local function validateLibraryEntry(kind, value)
    if kind == "words" then
        return type(value) == "string" and value ~= "", "replacement must be non-empty text"
    end
    if kind == "commands" then
        return type(value) == "string" and string.sub(value, 1, 1) == "/",
            "command replacement must start with /"
    end
    if kind == "symbols" then
        if type(value) == "string" then
            return true
        end
        if type(value) == "table" and type(value.text) == "string" then
            local mode = value.mode or "tight"
            return symbolModes[mode] == true, "symbol mode must be tight, open, close, or loose"
        end
        return false, "symbol must be text or a { text, mode } table"
    end
    return false, "unknown library category"
end

function addon.GetSettingNames()
    local names = {}
    for name in pairs(settingRules) do
        table.insert(names, name)
    end
    table.sort(names)
    return names
end

function addon.GetSettingSchema()
    return copyTable(settingRules)
end

function addon.GetLibrarySchema()
    return copyTable(librarySchema)
end

function addon.RegisterSettingsOpener(callback)
    if type(callback) ~= "function" then
        return false, "settings opener must be a function"
    end
    settingsOpener = callback
    return true
end

function addon.OpenSettings(section)
    if not settingsOpener then
        return false, "settings UI is not installed"
    end
    settingsOpener(section)
    return true
end

function addon.GetSettings()
    return copyTable(ensureDatabase().settings)
end

function addon.GetSetting(name)
    return ensureDatabase().settings[name]
end

function addon.SetSetting(name, value)
    local ok, err = validateSetting(name, value)
    if not ok then
        return false, err
    end
    local db = ensureDatabase()
    db.settings[name] = value
    bumpRevision(db)
    return true
end

function addon.ClearSetting(name)
    if not settingRules[name] then
        return false, "unknown setting"
    end
    local db = ensureDatabase()
    db.settings[name] = nil
    bumpRevision(db)
    return true
end

function addon.GetLibraryEntries(kind)
    if not libraryKinds[kind] then
        return nil, "unknown library category"
    end
    return copyTable(ensureDatabase()[kind])
end

function addon.SetLibraryEntry(kind, phrase, value)
    if not libraryKinds[kind] then
        return false, "unknown library category"
    end
    local key = normalizePhrase(phrase)
    if not key then
        return false, "phrase cannot be empty"
    end
    local ok, err = validateLibraryEntry(kind, value)
    if not ok then
        return false, err
    end
    local db = ensureDatabase()
    db[kind][key] = type(value) == "table" and copyTable(value) or value
    bumpRevision(db)
    return true
end

function addon.AddVocab(heard, replacement)
    return addon.SetLibraryEntry("words", heard, replacement)
end

function addon.DeleteLibraryEntry(kind, phrase)
    if not libraryKinds[kind] then
        return false, "unknown library category"
    end
    local key = normalizePhrase(phrase)
    if not key then
        return false, "phrase cannot be empty"
    end
    local db = ensureDatabase()
    db[kind][key] = nil
    bumpRevision(db)
    return true
end

function addon.Apply()
    if type(ReloadUI) ~= "function" then
        return false, "ReloadUI is unavailable"
    end
    ReloadUI()
    return true
end

ensureDatabase()

SLASH_MURMUR1 = "/murmur"
SlashCmdList.MURMUR = function(message)
    local command = string.lower(string.match(message or "", "^%s*(.-)%s*$"))
    if command == "apply" then
        local ok, err = addon.Apply()
        if not ok then
            print("Murmur: " .. err)
        end
    elseif command == "" or command == "ui" then
        local ok, err = addon.OpenSettings()
        if not ok then
            print("Murmur: " .. err)
        end
    elseif command == "library" then
        local ok, err = addon.OpenSettings("library")
        if not ok then
            print("Murmur: " .. err)
        end
    else
        print("Murmur: use /murmur, /murmur library, or /murmur apply.")
    end
end
