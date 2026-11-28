local addon = MurmurAddon
local colors = {
    background = { 0.075, 0.085, 0.095, 0.98 },
    panel = { 0.12, 0.135, 0.15, 1 },
    row = { 0.15, 0.165, 0.18, 1 },
    border = { 0.27, 0.30, 0.33, 1 },
    text = { 0.93, 0.94, 0.96, 1 },
    muted = { 0.68, 0.72, 0.76, 1 },
    accent = { 0.32, 0.72, 0.75, 1 },
    error = { 1, 0.42, 0.38, 1 },
}

-- One flat list of sidebar categories. "settings" categories render the
-- existing config fields; "library" categories render the word/command/
-- symbol lists. Both kinds share the same sidebar, content pane, and
-- scroll frame -- there is no separate "home" screen or popup dialog.
local categories = {
    { key = "voice", title = "Voice", type = "settings",
        fields = { "key", "mode", "min_hold", "release_tail", "max_seconds" } },
    { key = "speech", title = "Speech", type = "settings",
        fields = { "model", "language", "device", "compute_type", "prompt", "input_device" } },
    { key = "chat", title = "Chat", type = "settings",
        fields = { "input", "open_key", "channel", "require_wow_focus" } },
    { key = "feedback", title = "Feedback", type = "settings", fields = { "sounds", "notify" } },
    { key = "advanced", title = "Advanced", type = "settings",
        fields = { "library", "wow_dir", "exit_with_wow" } },
    { key = "words", title = "Words", type = "library",
        hint = "Listen for / Replace with are plain words (case is kept). "
            .. "Spaces and hyphens are treated the same." },
    { key = "commands", title = "Commands", type = "library",
        hint = "Phrase is what Whisper might mishear. Command must start with / "
            .. "(e.g. /g, /p, /2) - entries without a leading / are rejected." },
    { key = "symbols", title = "Symbols", type = "library",
        hint = "Phrase is the spoken words (e.g. \"open paren\"). Text is the literal "
            .. "symbol to insert (e.g. \"(\"). Spacing: tight=no gaps, open=space after, "
            .. "close=space before, loose=normal spacing." },
}
local symbolModes = { "tight", "open", "close", "loose" }
local dropdownCounter = 0

local function backdrop(frame, color, border)
    frame:SetBackdrop({
        bgFile = "Interface\\Buttons\\WHITE8X8",
        edgeFile = "Interface\\Buttons\\WHITE8X8",
        edgeSize = 1,
        insets = { left = 1, right = 1, top = 1, bottom = 1 },
    })
    frame:SetBackdropColor(unpack(color or colors.panel))
    frame:SetBackdropBorderColor(unpack(border or colors.border))
end

local function makeText(parent, value, size, color, justify)
    local font = parent:CreateFontString(nil, "OVERLAY", "GameFontNormal")
    font:SetFont("Fonts\\FRIZQT__.TTF", size or 12, "")
    font:SetTextColor(unpack(color or colors.text))
    font:SetJustifyH(justify or "LEFT")
    font:SetText(value or "")
    return font
end

local function makeButton(parent, value, width, height, callback)
    local button = CreateFrame("Button", nil, parent, "BackdropTemplate")
    button:SetSize(width, height)
    backdrop(button, colors.panel, colors.border)
    button:RegisterForClicks("LeftButtonUp")
    button.selected = false
    button.label = makeText(button, value, 12, colors.text, "CENTER")
    button.label:SetPoint("CENTER", button, "CENTER", 0, 0)
    button:SetScript("OnEnter", function(self)
        self:SetBackdropColor(unpack(colors.row))
        self:SetBackdropBorderColor(unpack(colors.accent))
    end)
    button:SetScript("OnLeave", function(self)
        self:SetBackdropColor(unpack(self.selected and colors.row or colors.panel))
        self:SetBackdropBorderColor(unpack(self.selected and colors.accent or colors.border))
    end)
    button:SetScript("OnClick", callback)
    return button
end

local function setButtonText(button, value, color)
    button.label:SetText(value)
    button.label:SetTextColor(unpack(color or colors.text))
end

-- Tracks every EditBox we hand out so a category switch can force-clear
-- focus before hiding/recreating rows. WoW does not clear keyboard focus
-- just because a frame is hidden, so without this a stale, invisible
-- EditBox from a previous render can keep swallowing keystrokes typed into
-- its visible replacement.
local allEditBoxes = {}

local function makeEditBox(parent, width, height, multiline, maxLetters, placeholder)
    local box = CreateFrame("EditBox", nil, parent, "BackdropTemplate")
    box:SetSize(width, height)
    box:SetAutoFocus(false)
    box:EnableMouse(true)
    box:EnableKeyboard(true)
    box:SetFont("Fonts\\FRIZQT__.TTF", 12, "")
    box:SetTextColor(unpack(colors.text))
    box:SetTextInsets(8, 8, 5, 5)
    box:SetMaxLetters(maxLetters or 255)
    box:SetMultiLine(multiline or false)
    box:SetScript("OnMouseDown", function(self) self:SetFocus() end)
    box:SetScript("OnMouseUp", function(self) self:SetFocus() end)
    box:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
    box:SetScript("OnEditFocusGained", function(self)
        self:SetBackdropBorderColor(unpack(colors.accent))
    end)
    box:SetScript("OnEditFocusLost", function(self)
        self:SetBackdropBorderColor(unpack(colors.border))
    end)
    backdrop(box, colors.background, colors.border)

    if placeholder then
        local hint = box:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
        hint:SetFont("Fonts\\FRIZQT__.TTF", 12, "")
        hint:SetPoint("LEFT", box, "LEFT", 8, 0)
        hint:SetPoint("RIGHT", box, "RIGHT", -8, 0)
        hint:SetJustifyH("LEFT")
        hint:SetTextColor(unpack(colors.muted))
        hint:SetText(placeholder)
        local function refreshHint()
            hint:SetShown(box:GetText() == "" and not box:HasFocus())
        end
        box:HookScript("OnTextChanged", refreshHint)
        box:HookScript("OnEditFocusGained", refreshHint)
        box:HookScript("OnEditFocusLost", refreshHint)
        refreshHint()
    end

    allEditBoxes[#allEditBoxes + 1] = box
    return box
end

-- Clears focus from every EditBox we've ever created. Safe to call even on
-- hidden/stale boxes; see the comment on allEditBoxes above.
local function clearAllEditBoxFocus()
    for _, box in ipairs(allEditBoxes) do
        if box:HasFocus() then box:ClearFocus() end
    end
end

local function normalizedPhrase(value)
    value = string.lower(string.gsub(value or "", "^%s*(.-)%s*$", "%1"))
    return string.gsub(value, "[%s%-]+", " ")
end

local root = CreateFrame("Frame", "MurmurSettingsWindow", UIParent, "BackdropTemplate")
root:SetSize(760, 560)
root:SetPoint("CENTER")
root:SetFrameStrata("DIALOG")
root:SetClampedToScreen(true)
root:EnableMouse(true)
root:SetMovable(true)
root:RegisterForDrag("LeftButton")
root:SetScript("OnDragStart", root.StartMoving)
root:SetScript("OnDragStop", root.StopMovingOrSizing)
root:Hide()
backdrop(root, colors.background, colors.border)

local header = CreateFrame("Frame", nil, root)
header:SetPoint("TOPLEFT", root, "TOPLEFT", 12, -10)
header:SetPoint("TOPRIGHT", root, "TOPRIGHT", -12, -10)
header:SetHeight(28)

local closeButton = makeButton(header, "X", 30, 26, function() root:Hide() end)
closeButton:SetPoint("RIGHT", header, "RIGHT", -2, 0)
local title = makeText(header, "Murmur", 18, colors.text, "CENTER")
title:SetPoint("CENTER", header, "CENTER", 0, 0)

local footer = CreateFrame("Frame", nil, root)
footer:SetPoint("BOTTOMLEFT", root, "BOTTOMLEFT", 16, 12)
footer:SetPoint("BOTTOMRIGHT", root, "BOTTOMRIGHT", -16, 12)
footer:SetHeight(30)
local footerStatus = makeText(footer, "", 11, colors.muted)
footerStatus:SetPoint("LEFT", footer, "LEFT", 4, 0)
footerStatus:SetWidth(480)
footerStatus:SetJustifyH("LEFT")

local function markDirty()
    footerStatus:SetText("Changes staged. Apply & Reload saves them for Murmur.")
    footerStatus:SetTextColor(unpack(colors.accent))
end

local applyButton = makeButton(footer, "Apply & Reload UI", 164, 30, function()
    local ok, err = addon.Apply()
    if not ok then
        footerStatus:SetText(err or "Could not apply changes")
        footerStatus:SetTextColor(unpack(colors.error))
    end
end)
applyButton:SetPoint("RIGHT", footer, "RIGHT", -2, 0)

-- Sidebar: one flat, always-visible list covering both settings and
-- library categories.
local sidebar = CreateFrame("Frame", nil, root, "BackdropTemplate")
sidebar:SetPoint("TOPLEFT", root, "TOPLEFT", 12, -50)
sidebar:SetPoint("BOTTOMLEFT", root, "BOTTOMLEFT", 12, 50)
sidebar:SetWidth(142)
backdrop(sidebar, colors.panel)

-- Content: one title, one hint line, one scroll frame. Reused for every
-- category instead of a separate home screen / popup dialog per feature.
local content = CreateFrame("Frame", nil, root)
content:SetPoint("TOPLEFT", sidebar, "TOPRIGHT", 10, 0)
content:SetPoint("BOTTOMRIGHT", root, "BOTTOMRIGHT", -12, 50)

local contentTitle = makeText(content, "", 16, colors.text)
contentTitle:SetPoint("TOPLEFT", content, "TOPLEFT", 4, -4)

local contentHint = makeText(content, "", 10, colors.muted)
contentHint:SetPoint("TOPLEFT", content, "TOPLEFT", 4, -26)
contentHint:SetPoint("TOPRIGHT", content, "TOPRIGHT", -4, -26)
contentHint:SetJustifyH("LEFT")
contentHint:SetWordWrap(true)
contentHint:SetHeight(28)

local scroll = CreateFrame("ScrollFrame", nil, content, "UIPanelScrollFrameTemplate")
scroll:SetPoint("TOPLEFT", content, "TOPLEFT", 0, -58)
scroll:SetPoint("BOTTOMRIGHT", content, "BOTTOMRIGHT", -4, 0)
local scrollChild = CreateFrame("Frame", nil, scroll)
scrollChild:SetWidth(560)
scrollChild:SetHeight(1)
scroll:SetScrollChild(scrollChild)

local rows = {}
local sidebarButtons = {}
local activeCategory = categories[1].key
local renderCategory

local function settingStatus(name)
    if addon.GetSetting(name) == nil then
        return "Unset — using config.toml"
    end
    return "Override staged for Murmur"
end

local function setSetting(name, value, status)
    local ok, err
    if value == nil then
        ok, err = addon.ClearSetting(name)
    else
        ok, err = addon.SetSetting(name, value)
    end
    if not ok then
        status:SetText(err or "Invalid value")
        status:SetTextColor(unpack(colors.error))
        return false
    end
    status:SetText(value == nil and "Using config.toml" or "Override staged for Murmur")
    status:SetTextColor(unpack(colors.muted))
    markDirty()
    return true
end

local function makeChoiceControl(parent, name, rule, status)
    dropdownCounter = dropdownCounter + 1
    local dropdown = CreateFrame(
        "Frame", "MurmurSettingDropdown" .. dropdownCounter, parent, "UIDropDownMenuTemplate")
    dropdown:SetPoint("TOPLEFT", parent, "TOPLEFT", 214, -7)
    UIDropDownMenu_SetWidth(dropdown, 205)

    local function refresh()
        local value = addon.GetSetting(name)
        UIDropDownMenu_SetText(dropdown, value or "Use config.toml")
    end

    UIDropDownMenu_Initialize(dropdown, function(_, level)
        local info = UIDropDownMenu_CreateInfo()
        info.text = "Use config.toml"
        info.checked = addon.GetSetting(name) == nil
        info.func = function()
            if setSetting(name, nil, status) then refresh() end
        end
        UIDropDownMenu_AddButton(info, level)
        for _, choice in ipairs(rule.values or {}) do
            local selectedChoice = choice
            local option = UIDropDownMenu_CreateInfo()
            option.text = selectedChoice
            option.checked = addon.GetSetting(name) == selectedChoice
            option.func = function()
                if setSetting(name, selectedChoice, status) then refresh() end
            end
            UIDropDownMenu_AddButton(option, level)
        end
    end)
    refresh()
end

local function addRow(height)
    local row = CreateFrame("Frame", nil, scrollChild, "BackdropTemplate")
    row:SetSize(560, height)
    backdrop(row, colors.row, colors.border)
    rows[#rows + 1] = row
    return row
end

local function renderSettingsFields(category, y)
    for _, name in ipairs(category.fields) do
        local rule = addon.GetSettingSchema()[name]
        if rule then
            local rowHeight = name == "prompt" and 92 or 64
            local row = addRow(rowHeight)
            row:SetPoint("TOPLEFT", scrollChild, "TOPLEFT", 0, y)

            local label = makeText(row, rule.label or name, 13, colors.text)
            label:SetPoint("TOPLEFT", row, "TOPLEFT", 12, -10)
            label:SetWidth(190)
            local status = makeText(row, settingStatus(name), 10, colors.muted)
            status:SetPoint("TOPLEFT", row, "TOPLEFT", 12, -34)
            status:SetWidth(200)
            status:SetWordWrap(false)

            local reset = makeButton(row, "Reset", 58, 25, function()
                if setSetting(name, nil, status) then renderCategory(category) end
            end)
            reset:SetPoint("RIGHT", row, "RIGHT", -8, 0)

            if rule.type == "choice" then
                makeChoiceControl(row, name, rule, status)
            elseif rule.type == "boolean" then
                local toggle
                toggle = makeButton(row, "", 190, 30, function()
                    local value = addon.GetSetting(name)
                    if value == nil then
                        setSetting(name, true, status)
                    elseif value then
                        setSetting(name, false, status)
                    else
                        setSetting(name, nil, status)
                    end
                    setButtonText(toggle, addon.GetSetting(name) == nil and "Use config.toml"
                        or (addon.GetSetting(name) and "On" or "Off"))
                end)
                toggle:SetPoint("TOPLEFT", row, "TOPLEFT", 214, -16)
                local value = addon.GetSetting(name)
                setButtonText(toggle, value == nil and "Use config.toml" or (value and "On" or "Off"))
            else
                local multiline = name == "prompt"
                local box = makeEditBox(row, 252, multiline and 66 or 30, multiline, 1000)
                box:SetPoint("TOPLEFT", row, "TOPLEFT", 214, multiline and -10 or -16)
                local value = addon.GetSetting(name)
                local initialText = value == nil and "" or tostring(value)
                box:SetText(initialText)
                local function commit()
                    local raw = box:GetText()
                    if raw == initialText then return end
                    local parsed = raw
                    if rule.type == "number" then
                        parsed = tonumber(raw)
                    end
                    if rule.type == "number" and parsed == nil then
                        status:SetText("Enter a number, or Reset to use config.toml")
                        status:SetTextColor(unpack(colors.error))
                        return
                    end
                    if setSetting(name, parsed, status) then
                        status:SetText("Override staged for Murmur")
                        initialText = raw
                    end
                end
                box:SetScript("OnEnterPressed", function(self)
                    commit()
                    self:ClearFocus()
                end)
                box:SetScript("OnEditFocusLost", commit)
            end
            y = y - rowHeight - 8
        end
    end
    return y
end

-- One row is used both for existing library entries and for the "add new
-- entry" field at the top of the list; isNew picks the button/behaviour.
local function addLibraryRow(category, oldPhrase, value, isNew, y)
    local kind = category.key
    local row = addRow(44)
    row:SetPoint("TOPLEFT", scrollChild, "TOPLEFT", 0, y)

    local placeholders = {
        words = { "e.g. berry", "e.g. barry" },
        commands = { "e.g. gild", "e.g. /g" },
        symbols = { "e.g. open paren", "e.g. (" },
    }
    local phraseWidth = kind == "symbols" and 150 or 190
    local phrase = makeEditBox(row, phraseWidth, 28, false, 120,
        isNew and placeholders[kind][1] or nil)
    phrase:SetPoint("LEFT", row, "LEFT", 8, 0)
    if not isNew then phrase:SetText(oldPhrase) end

    local textValue, mode = value, "tight"
    if kind == "symbols" and type(value) == "table" then
        textValue, mode = value.text, value.mode or "tight"
    end
    local valueWidth = kind == "symbols" and 150 or 190
    local replacement = makeEditBox(row, valueWidth, 28, false, 255,
        isNew and placeholders[kind][2] or nil)
    replacement:SetPoint("LEFT", phrase, "RIGHT", 8, 0)
    if not isNew then
        replacement:SetText(type(textValue) == "string" and textValue or "")
    end

    local modeButton
    if kind == "symbols" then
        modeButton = makeButton(row, mode, 68, 26, function()
            local index = 1
            for i, current in ipairs(symbolModes) do
                if current == mode then index = i break end
            end
            mode = symbolModes[index % #symbolModes + 1]
            setButtonText(modeButton, mode)
        end)
        modeButton:SetPoint("LEFT", replacement, "RIGHT", 6, 0)
    end

    local function commit()
        local newPhrase = phrase:GetText()
        local newValue = replacement:GetText()
        local entryValue = kind == "symbols" and { text = newValue, mode = mode } or newValue
        local ok, err = addon.SetLibraryEntry(kind, newPhrase, entryValue)
        if not ok then
            contentHint:SetText(err)
            contentHint:SetTextColor(unpack(colors.error))
            return
        end
        if not isNew and normalizedPhrase(newPhrase) ~= normalizedPhrase(oldPhrase) then
            addon.DeleteLibraryEntry(kind, oldPhrase)
        end
        markDirty()
        renderCategory(category)
    end

    if isNew then
        local add = makeButton(row, "Add", 54, 26, commit)
        add:SetPoint("RIGHT", row, "RIGHT", -4, 0)
    else
        local save = makeButton(row, "Save", 54, 26, commit)
        save:SetPoint("RIGHT", row, "RIGHT", -62, 0)
        local remove = makeButton(row, "Delete", 54, 26, function()
            local ok, err = addon.DeleteLibraryEntry(kind, oldPhrase)
            if not ok then
                contentHint:SetText(err)
                contentHint:SetTextColor(unpack(colors.error))
                return
            end
            markDirty()
            renderCategory(category)
        end)
        remove:SetPoint("RIGHT", row, "RIGHT", -4, 0)
    end
end

local function renderLibraryEntries(category, y)
    y = y - 52 -- gap between the "add new" row and the list
    local entries = addon.GetLibraryEntries(category.key) or {}
    local keys = {}
    for key in pairs(entries) do table.insert(keys, key) end
    table.sort(keys)
    for _, phrase in ipairs(keys) do
        addLibraryRow(category, phrase, entries[phrase], false, y)
        y = y - 52
    end
    return y
end

renderCategory = function(category)
    clearAllEditBoxFocus()
    for _, row in ipairs(rows) do row:Hide() end
    rows = {}
    activeCategory = category.key

    for key, button in pairs(sidebarButtons) do
        button.selected = key == activeCategory
        button:SetBackdropColor(unpack(button.selected and colors.row or colors.panel))
        button:SetBackdropBorderColor(unpack(button.selected and colors.accent or colors.border))
        button.label:SetTextColor(unpack(button.selected and colors.accent or colors.text))
    end

    contentTitle:SetText(category.title)
    local y = -4
    if category.type == "settings" then
        contentHint:SetText("")
        y = renderSettingsFields(category, y)
    else
        contentHint:SetText(category.hint)
        contentHint:SetTextColor(unpack(colors.muted))
        addLibraryRow(category, nil, nil, true, y)
        y = renderLibraryEntries(category, y)
    end
    scrollChild:SetHeight(math.max(1, -y))
    scroll:SetVerticalScroll(0)
end

for i, category in ipairs(categories) do
    local selectedCategory = category
    local button = makeButton(sidebar, category.title, 124, 32, function()
        renderCategory(selectedCategory)
    end)
    local gap = i > 5 and 16 or 0 -- extra gap between settings and library groups
    button:SetPoint("TOPLEFT", sidebar, "TOPLEFT", 8, -10 - ((i - 1) * 38) - gap)
    sidebarButtons[category.key] = button
end

local categoriesByKey = {}
for _, category in ipairs(categories) do
    categoriesByKey[category.key] = category
end

addon.RegisterSettingsOpener(function(section)
    root:Show()
    renderCategory(categoriesByKey[section == "library" and "words" or "voice"])
end)

local function positionMinimapButton(button)
    local angle = tonumber(MurmurDB.minimapAngle) or 220
    local radius = (Minimap:GetWidth() / 2) + 8
    button:ClearAllPoints()
    button:SetPoint("CENTER", Minimap, "CENTER",
        math.cos(math.rad(angle)) * radius, math.sin(math.rad(angle)) * radius)
end

local function createMinimapButton()
    if type(MurmurDB.minimapAngle) ~= "number" then
        MurmurDB.minimapAngle = 220
    end
    local button = CreateFrame("Button", "MurmurMinimapButton", Minimap)
    button:SetSize(32, 32)
    button:SetFrameStrata("MEDIUM")
    button:SetFrameLevel(Minimap:GetFrameLevel() + 5)
    button:SetMovable(true)
    button:EnableMouse(true)
    button:RegisterForClicks("LeftButtonUp")
    button:RegisterForDrag("RightButton")
    button:SetNormalTexture("Interface\\Icons\\INV_Misc_Note_01")
    button:GetNormalTexture():SetTexCoord(0.08, 0.92, 0.08, 0.92)
    button:SetHighlightTexture("Interface\\Minimap\\UI-Minimap-ZoomButton-Highlight")
    positionMinimapButton(button)
    button:SetScript("OnClick", function() addon.OpenSettings() end)
    button:SetScript("OnDragStart", function(self) self:StartMoving() end)
    button:SetScript("OnDragStop", function(self)
        self:StopMovingOrSizing()
        local scale = UIParent:GetScale()
        local x, y = GetCursorPosition()
        local centerX, centerY = Minimap:GetCenter()
        x, y = x / scale, y / scale
        MurmurDB.minimapAngle = math.deg(math.atan2(y - centerY, x - centerX))
        positionMinimapButton(self)
    end)
    button:SetScript("OnEnter", function(self)
        GameTooltip:SetOwner(self, "ANCHOR_LEFT")
        GameTooltip:AddLine("Murmur", unpack(colors.text))
        GameTooltip:AddLine("Left-click to open settings", unpack(colors.muted))
        GameTooltip:AddLine("Right-drag to move", unpack(colors.muted))
        GameTooltip:Show()
    end)
    button:SetScript("OnLeave", function() GameTooltip:Hide() end)
end

local loader = CreateFrame("Frame")
loader:RegisterEvent("ADDON_LOADED")
loader:SetScript("OnEvent", function(_, _, name)
    if name ~= "Murmur" then return end
    createMinimapButton()
    loader:UnregisterEvent("ADDON_LOADED")
end)
