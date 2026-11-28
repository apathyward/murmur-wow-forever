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

local settingPages = {
    { key = "voice", title = "Voice", fields = { "key", "mode", "min_hold", "release_tail", "max_seconds" } },
    { key = "speech", title = "Speech", fields = {
        "model", "language", "device", "compute_type", "prompt", "input_device"
    } },
    { key = "chat", title = "Chat", fields = { "input", "open_key", "channel", "require_wow_focus" } },
    { key = "feedback", title = "Feedback", fields = { "sounds", "notify" } },
    { key = "advanced", title = "Advanced", fields = { "library", "wow_dir", "exit_with_wow" } },
}

local libraryTabs = {
    { key = "words", label = "Words" },
    { key = "commands", label = "Commands" },
    { key = "symbols", label = "Symbols" },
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

local function makeEditBox(parent, width, height, multiline, maxLetters)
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
    return box
end

local function normalizedPhrase(value)
    value = string.lower(string.gsub(value or "", "^%s*(.-)%s*$", "%1"))
    return string.gsub(value, "[%s%-]+", " ")
end

local function markDirty()
    if MurmurSettingsWindow and MurmurSettingsWindow.footerStatus then
        MurmurSettingsWindow.footerStatus:SetText(
            "Changes staged. Apply & Reload saves them for Murmur.")
        MurmurSettingsWindow.footerStatus:SetTextColor(unpack(colors.accent))
    end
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

local root = CreateFrame("Frame", "MurmurSettingsWindow", UIParent, "BackdropTemplate")
root:SetSize(800, 640)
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
header:SetHeight(38)
header:EnableMouse(true)
header:RegisterForDrag("LeftButton")
header:SetScript("OnDragStart", function() root:StartMoving() end)
header:SetScript("OnDragStop", function() root:StopMovingOrSizing() end)

local closeButton = makeButton(header, "X", 30, 26, function() root:Hide() end)
closeButton:SetPoint("RIGHT", header, "RIGHT", -2, 0)
local title = makeText(header, "Murmur", 18, colors.text, "CENTER")
title:SetPoint("CENTER", header, "CENTER", 0, 0)

local body = CreateFrame("Frame", nil, root)
body:SetPoint("TOPLEFT", root, "TOPLEFT", 18, -56)
body:SetPoint("BOTTOMRIGHT", root, "BOTTOMRIGHT", -18, 58)

local footer = CreateFrame("Frame", nil, root)
footer:SetPoint("BOTTOMLEFT", root, "BOTTOMLEFT", 16, 12)
footer:SetPoint("BOTTOMRIGHT", root, "BOTTOMRIGHT", -16, 12)
footer:SetHeight(34)
root.footerStatus = makeText(footer, "Choose Settings or open your library.", 11, colors.muted)
root.footerStatus:SetPoint("LEFT", footer, "LEFT", 4, 0)
root.footerStatus:SetWidth(520)
root.footerStatus:SetJustifyH("LEFT")

local applyButton = makeButton(footer, "Apply & Reload UI", 164, 30, function()
    local ok, err = addon.Apply()
    if not ok then
        root.footerStatus:SetText(err or "Could not apply changes")
        root.footerStatus:SetTextColor(unpack(colors.error))
    end
end)
applyButton:SetPoint("RIGHT", footer, "RIGHT", -2, 0)

local home = CreateFrame("Frame", nil, body)
home:SetAllPoints(body)
local homeTitle = makeText(home, "Voice settings and personal library", 22, colors.text, "CENTER")
homeTitle:SetPoint("TOP", home, "TOP", 0, -72)
local homeDescription = makeText(
    home, "Configure Murmur, or add words and commands to your text library.", 13, colors.muted, "CENTER")
homeDescription:SetPoint("TOP", homeTitle, "BOTTOM", 0, -12)
local settingsButton = makeButton(home, "Settings", 230, 64, nil)
settingsButton:SetPoint("TOP", homeDescription, "BOTTOM", 0, -48)
local libraryButton = makeButton(home, "Edit Library", 230, 64, nil)
libraryButton:SetPoint("TOP", settingsButton, "BOTTOM", 0, -18)

local settings = CreateFrame("Frame", nil, body)
settings:SetAllPoints(body)
settings:Hide()
local sidebar = CreateFrame("Frame", nil, settings, "BackdropTemplate")
sidebar:SetPoint("TOPLEFT", settings, "TOPLEFT", 0, 0)
sidebar:SetPoint("BOTTOMLEFT", settings, "BOTTOMLEFT", 0, 0)
sidebar:SetWidth(142)
backdrop(sidebar, colors.panel)

local scroll = CreateFrame("ScrollFrame", nil, settings, "UIPanelScrollFrameTemplate")
scroll:SetPoint("TOPLEFT", settings, "TOPLEFT", 158, 0)
scroll:SetPoint("BOTTOMRIGHT", settings, "BOTTOMRIGHT", -4, 0)
local settingsContent = CreateFrame("Frame", nil, scroll)
settingsContent:SetWidth(600)
settingsContent:SetHeight(1)
scroll:SetScrollChild(settingsContent)

local categoryButtons = {}
local categoryRows = {}
local currentCategory = "voice"
local currentScreen = "home"
local renderLibrary
local settingsPageTitle = makeText(settings, "", 16, colors.text)
settingsPageTitle:SetPoint("TOPLEFT", scroll, "TOPLEFT", 12, -8)

local function settingStatus(name)
    if addon.GetSetting(name) == nil then
        return "Unset — using config.toml"
    end
    return "Override staged for Murmur"
end

local function renderSettingsPage(page)
    for _, row in ipairs(categoryRows) do row:Hide() end
    categoryRows = {}
    currentCategory = page.key
    settingsPageTitle:SetText(page.title)

    local y = -42
    for _, name in ipairs(page.fields) do
        local fieldName = name
        local rule = addon.GetSettingSchema()[fieldName]
        if rule then
            local rowHeight = fieldName == "prompt" and 92 or 64
            local row = CreateFrame("Frame", nil, settingsContent, "BackdropTemplate")
            row:SetSize(568, rowHeight)
            row:SetPoint("TOPLEFT", settingsContent, "TOPLEFT", 4, y)
            backdrop(row, colors.row, colors.border)
            categoryRows[#categoryRows + 1] = row

            local label = makeText(row, rule.label or name, 13, colors.text)
            label:SetPoint("TOPLEFT", row, "TOPLEFT", 12, -10)
            label:SetWidth(190)
            local status = makeText(row, settingStatus(name), 10, colors.muted)
            status:SetPoint("TOPLEFT", row, "TOPLEFT", 12, -34)
            status:SetWidth(200)
            status:SetWordWrap(false)

            local reset = makeButton(row, "Reset", 58, 25, function()
                if setSetting(fieldName, nil, status) then renderSettingsPage(page) end
            end)
            reset:SetPoint("RIGHT", row, "RIGHT", -8, 0)

            if rule.type == "choice" then
                makeChoiceControl(row, fieldName, rule, status)
            elseif rule.type == "boolean" then
                local toggle
                toggle = makeButton(row, "", 190, 30, function()
                    local value = addon.GetSetting(fieldName)
                    if value == nil then
                        setSetting(fieldName, true, status)
                    elseif value then
                        setSetting(fieldName, false, status)
                    else
                        setSetting(fieldName, nil, status)
                    end
                    setButtonText(toggle, addon.GetSetting(fieldName) == nil and "Use config.toml"
                        or (addon.GetSetting(fieldName) and "On" or "Off"))
                end)
                toggle:SetPoint("TOPLEFT", row, "TOPLEFT", 214, -16)
                local value = addon.GetSetting(fieldName)
                setButtonText(toggle, value == nil and "Use config.toml" or (value and "On" or "Off"))
            else
                local multiline = fieldName == "prompt"
                local box = makeEditBox(row, 252, multiline and 66 or 30, multiline, 1000)
                box:SetPoint("TOPLEFT", row, "TOPLEFT", 214, multiline and -10 or -16)
                local value = addon.GetSetting(fieldName)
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
                    if setSetting(fieldName, parsed, status) then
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
    settingsContent:SetHeight(math.max(1, -y))
    scroll:SetVerticalScroll(0)
end

for i, page in ipairs(settingPages) do
    local selectedPage = page
    local button = makeButton(sidebar, selectedPage.title, 124, 34, function()
        renderSettingsPage(selectedPage)
    end)
    button:SetPoint("TOPLEFT", sidebar, "TOPLEFT", 8, -12 - ((i - 1) * 42))
    categoryButtons[selectedPage.key] = button
end

local libraryOverlay = CreateFrame("Frame", nil, root, "BackdropTemplate")
libraryOverlay:SetPoint("TOPLEFT", root, "TOPLEFT", 20, -54)
libraryOverlay:SetPoint("BOTTOMRIGHT", root, "BOTTOMRIGHT", -20, 54)
libraryOverlay:SetFrameStrata("DIALOG")
libraryOverlay:SetFrameLevel(root:GetFrameLevel() + 10)
libraryOverlay:EnableMouse(true)
backdrop(libraryOverlay, colors.background, colors.accent)
libraryOverlay:Hide()

local libraryTitle = makeText(libraryOverlay, "Personal Library", 17, colors.text)
libraryTitle:SetPoint("TOPLEFT", libraryOverlay, "TOPLEFT", 16, -14)
local libraryClose = makeButton(libraryOverlay, "Close", 64, 25, function()
    libraryOverlay:Hide()
    if currentScreen == "settings" then settings:Show() else home:Show() end
end)
libraryClose:SetPoint("TOPRIGHT", libraryOverlay, "TOPRIGHT", -14, -12)

local libraryStatus = makeText(libraryOverlay, "", 10, colors.muted)
libraryStatus:SetPoint("TOPLEFT", libraryOverlay, "TOPLEFT", 18, -74)
libraryStatus:SetWidth(620)

local libraryScroll = CreateFrame("ScrollFrame", nil, libraryOverlay)
libraryScroll:SetPoint("TOPLEFT", libraryOverlay, "TOPLEFT", 14, -94)
libraryScroll:SetPoint("TOPRIGHT", libraryOverlay, "TOPRIGHT", -14, -94)
libraryScroll:SetHeight(270)
libraryScroll:EnableMouseWheel(true)
libraryScroll:SetScript("OnMouseWheel", function(self, delta)
    local scroll = self:GetVerticalScroll() - delta * 48
    self:SetVerticalScroll(math.max(0, math.min(self:GetVerticalScrollRange(), scroll)))
end)
local libraryContent = CreateFrame("Frame", nil, libraryScroll)
libraryContent:SetWidth(724)
libraryContent:SetHeight(1)
libraryScroll:SetScrollChild(libraryContent)

local newEntryPanel = CreateFrame("Frame", nil, libraryOverlay, "BackdropTemplate")
newEntryPanel:SetPoint("TOPLEFT", libraryOverlay, "TOPLEFT", 14, -374)
newEntryPanel:SetSize(720, 104)
backdrop(newEntryPanel, colors.panel, colors.border)
local newEntryTitle = makeText(newEntryPanel, "", 12, colors.text)
newEntryTitle:SetPoint("TOPLEFT", newEntryPanel, "TOPLEFT", 10, -9)

local libraryTabsBar = CreateFrame("Frame", nil, libraryOverlay)
libraryTabsBar:SetPoint("TOPLEFT", libraryOverlay, "TOPLEFT", 16, -42)
libraryTabsBar:SetSize(500, 28)
local activeLibrary = "words"
local libraryRows = {}
local libraryControls = {}
local libraryTabButtons = {}

local function normalizedEntries(kind)
    local entries = addon.GetLibraryEntries(kind) or {}
    local keys = {}
    for key in pairs(entries) do table.insert(keys, key) end
    table.sort(keys)
    return entries, keys
end

local function showLibraryError(message)
    libraryStatus:SetText(message
        or "Click a field to type. Add entries below; Save/Delete edits existing entries. "
            .. "Apply & Reload UI saves changes.")
    libraryStatus:SetTextColor(message and colors.error or colors.muted)
end

local function addLibraryRow(kind, oldPhrase, rowIndex, entries)
    local value = entries[oldPhrase]
    local row = CreateFrame("Frame", nil, libraryContent, "BackdropTemplate")
    row:SetSize(704, 42)
    row:SetPoint("TOPLEFT", libraryContent, "TOPLEFT", 2, -((rowIndex - 1) * 48))
    backdrop(row, colors.row, colors.border)
    libraryRows[#libraryRows + 1] = row

    local phraseWidth = kind == "symbols" and 205 or 250
    local phrase = makeEditBox(row, phraseWidth, 27, false, 120)
    phrase:SetPoint("LEFT", row, "LEFT", 8, 0)
    phrase:SetText(oldPhrase)
    local textValue, mode = value, "tight"
    if kind == "symbols" and type(value) == "table" then
        textValue, mode = value.text, value.mode or "tight"
    end
    local replacement = makeEditBox(row, kind == "symbols" and 190 or 250, 27, false, 255)
    replacement:SetPoint("LEFT", phrase, "RIGHT", 8, 0)
    replacement:SetText(type(textValue) == "string" and textValue or "")

    local modeButton
    if kind == "symbols" then
        modeButton = makeButton(row, mode, 72, 25, function()
            local index = 1
            for i, current in ipairs(symbolModes) do
                if current == mode then index = i break end
            end
            mode = symbolModes[index % #symbolModes + 1]
            setButtonText(modeButton, mode)
        end)
        modeButton:SetPoint("LEFT", replacement, "RIGHT", 7, 0)
    end

    local save = makeButton(row, "Save", 54, 25, function()
        local newPhrase = phrase:GetText()
        local newValue = replacement:GetText()
        local entryValue = kind == "symbols" and { text = newValue, mode = mode } or newValue
        local ok, err = addon.SetLibraryEntry(kind, newPhrase, entryValue)
        if not ok then
            showLibraryError(err)
            return
        end
        if normalizedPhrase(newPhrase) ~= normalizedPhrase(oldPhrase) then
            addon.DeleteLibraryEntry(kind, oldPhrase)
        end
        markDirty()
        renderLibrary()
    end)
    save:SetPoint("RIGHT", row, "RIGHT", -66, 0)
    local remove = makeButton(row, "Delete", 58, 25, function()
        local ok, err = addon.DeleteLibraryEntry(kind, oldPhrase)
        if not ok then showLibraryError(err) return end
        markDirty()
        renderLibrary()
    end)
    remove:SetPoint("RIGHT", row, "RIGHT", -4, 0)
end

local function makeNewEntryFields(kind)
    for _, control in ipairs(libraryControls) do control:Hide() end
    libraryControls = {}
    local titles = {
        words = "Add a word replacement",
        commands = "Add a slash command",
        symbols = "Add a symbol",
    }
    newEntryTitle:SetText(titles[kind])

    local phraseLabel = makeText(newEntryPanel, kind == "words" and "Listen for" or "Phrase",
        10, colors.muted)
    phraseLabel:SetPoint("TOPLEFT", newEntryPanel, "TOPLEFT", 10, -30)
    local phrase = makeEditBox(newEntryPanel, kind == "symbols" and 205 or 240, 28, false, 120)
    phrase:SetPoint("TOPLEFT", newEntryPanel, "TOPLEFT", 8, -48)

    local valueLabel = makeText(newEntryPanel,
        kind == "words" and "Replace with" or (kind == "commands" and "Slash command" or "Text"),
        10, colors.muted)
    valueLabel:SetPoint("TOPLEFT", newEntryPanel, "TOPLEFT", kind == "symbols" and 230 or 265, -30)
    local replacement = makeEditBox(newEntryPanel, kind == "symbols" and 170 or 235, 28, false, 255)
    replacement:SetPoint("TOPLEFT", newEntryPanel, "TOPLEFT", kind == "symbols" and 228 or 263, -48)

    libraryControls[#libraryControls + 1] = phraseLabel
    libraryControls[#libraryControls + 1] = phrase
    libraryControls[#libraryControls + 1] = valueLabel
    libraryControls[#libraryControls + 1] = replacement

    local mode, modeButton
    if kind == "symbols" then
        mode = "tight"
        local modeLabel = makeText(newEntryPanel, "Spacing", 10, colors.muted)
        modeLabel:SetPoint("TOPLEFT", newEntryPanel, "TOPLEFT", 410, -30)
        modeButton = makeButton(newEntryPanel, mode, 78, 28, function()
            local index = 1
            for i, current in ipairs(symbolModes) do
                if current == mode then index = i break end
            end
            mode = symbolModes[index % #symbolModes + 1]
            setButtonText(modeButton, mode)
        end)
        modeButton:SetPoint("TOPLEFT", newEntryPanel, "TOPLEFT", 408, -48)
        libraryControls[#libraryControls + 1] = modeLabel
        libraryControls[#libraryControls + 1] = modeButton
    end

    local action = kind == "words" and "Add Mapping"
        or (kind == "commands" and "Add Command" or "Add Symbol")
    local addButton = makeButton(newEntryPanel, action, 126, 30, function()
        local ok, err
        if kind == "words" then
            ok, err = addon.AddVocab(phrase:GetText(), replacement:GetText())
        else
            local value = kind == "symbols"
                and { text = replacement:GetText(), mode = mode }
                or replacement:GetText()
            ok, err = addon.SetLibraryEntry(kind, phrase:GetText(), value)
        end
        if not ok then showLibraryError(err) return end
        phrase:SetText("")
        replacement:SetText("")
        markDirty()
        showLibraryError(nil)
        renderLibrary()
    end)
    addButton:SetPoint("RIGHT", newEntryPanel, "RIGHT", -8, -48)
    libraryControls[#libraryControls + 1] = addButton
end

renderLibrary = function()
    for _, row in ipairs(libraryRows) do row:Hide() end
    libraryRows = {}
    showLibraryError(nil)
    for key, button in pairs(libraryTabButtons) do
        button.selected = key == activeLibrary
        button:SetBackdropColor(unpack(button.selected and colors.row or colors.panel))
        button:SetBackdropBorderColor(unpack(button.selected and colors.accent or colors.border))
        button.label:SetTextColor(unpack(button.selected and colors.accent or colors.text))
    end
    local entries, keys = normalizedEntries(activeLibrary)
    for index, phrase in ipairs(keys) do
        addLibraryRow(activeLibrary, phrase, index, entries)
    end
    libraryContent:SetHeight(math.max(260, #keys * 48))
    libraryScroll:SetVerticalScroll(0)
    makeNewEntryFields(activeLibrary)
end

local function openLibrary()
    currentScreen = currentScreen == "settings" and "settings" or "home"
    home:Hide()
    settings:Hide()
    libraryOverlay:Show()
    renderLibrary()
end

for i, tab in ipairs(libraryTabs) do
    local selectedTab = tab
    local button = makeButton(libraryTabsBar, selectedTab.label, 106, 27, function()
        activeLibrary = selectedTab.key
        renderLibrary()
    end)
    button:SetPoint("LEFT", libraryTabsBar, "LEFT", (i - 1) * 114, 0)
    libraryTabButtons[selectedTab.key] = button
end

local function showSettings()
    currentScreen = "settings"
    home:Hide()
    libraryOverlay:Hide()
    settings:Show()
    renderSettingsPage(settingPages[1])
end

local function showHome()
    currentScreen = "home"
    settings:Hide()
    libraryOverlay:Hide()
    home:Show()
end

settingsButton:SetScript("OnClick", showSettings)
libraryButton:SetScript("OnClick", openLibrary)

addon.RegisterSettingsOpener(function(section)
    root:Show()
    if section == "library" then
        openLibrary()
    else
        showHome()
    end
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
