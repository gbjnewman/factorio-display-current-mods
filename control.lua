local C = require("constants")
local mod_gui = require("mod-gui")

local BUILTIN_MODS = {
    core = true,
    base = true,
    ["space-age"] = true,
    quality = true,
    ["elevated-rails"] = true,
    recycler = true
}

local SEPARATORS = {
    bullet = "  •  ",
    pipe = "  |  ",
    slash = "  /  ",
    comma = ", "
}

local TEST_SETTING_ALLOWLIST = {
    [C.INCLUDE_BUILTINS_SETTING] = true,
    [C.SHOW_VERSIONS_SETTING] = true,
    [C.SHOW_COUNT_SETTING] = true,
    [C.SEPARATOR_SETTING] = true,
    [C.SCROLL_SPEED_SETTING] = true
}

local function get_player_state(player)
    storage.current_mods_display = storage.current_mods_display or {}
    local state = storage.current_mods_display[player.name]
    if not state then
        state = {offset = 1, scroll_accumulator = 0, visible = false}
        storage.current_mods_display[player.name] = state
    end
    return state
end

local function get_player_setting(player, name)
    return settings.get_player_settings(player)[name].value
end

local function get_display_mode(player)
    if get_player_setting(player, C.MODE_SETTING) == "docked" then
        return "docked"
    end
    return "floating"
end

local function get_button_flow(player)
    return mod_gui.get_button_flow(player)
end

local function get_docked_button(player)
    return get_button_flow(player)[C.GUI_DOCKED_BUTTON_NAME]
end

local function get_gui_width(player)
    local available_width = player.display_resolution.width - (C.GUI_SNAP_MARGIN * 2)
    return math.max(C.MIN_GUI_WIDTH, math.min(C.DEFAULT_GUI_WIDTH, available_width))
end

local function next_utf8_offset(text, offset)
    local first_byte = string.byte(text, offset)
    if not first_byte then
        return 1
    end

    local character_bytes = 1
    if first_byte >= 240 then
        character_bytes = 4
    elseif first_byte >= 224 then
        character_bytes = 3
    elseif first_byte >= 192 then
        character_bytes = 2
    end

    local next_offset = offset + character_bytes
    if next_offset > #text then
        return 1
    end
    return next_offset
end

local function get_ticker_caption(state, max_bytes)
    if not state.scrollable then
        return state.ticker_text
    end

    max_bytes = max_bytes or C.MAX_CAPTION_BYTES
    local end_offset = math.min(#state.loop_text, state.offset + max_bytes - 1)
    while end_offset >= state.offset do
        local next_byte = string.byte(state.loop_text, end_offset + 1)
        if not next_byte or next_byte < 128 or next_byte >= 192 then
            break
        end
        end_offset = end_offset - 1
    end

    return string.sub(state.loop_text, state.offset, end_offset)
end

local function build_ticker_data(player)
    local include_builtins = get_player_setting(player, C.INCLUDE_BUILTINS_SETTING)
    local show_versions = get_player_setting(player, C.SHOW_VERSIONS_SETTING)
    local show_count = get_player_setting(player, C.SHOW_COUNT_SETTING)
    local separator = SEPARATORS[get_player_setting(player, C.SEPARATOR_SETTING)] or SEPARATORS.bullet

    local entries = {}
    for name, version in pairs(script.active_mods) do
        if include_builtins or not BUILTIN_MODS[name] then
            entries[#entries + 1] = {name = name, version = version}
        end
    end

    table.sort(entries, function(left, right)
        local left_name = string.lower(left.name)
        local right_name = string.lower(right.name)
        if left_name == right_name then
            return left.name < right.name
        end
        return left_name < right_name
    end)

    local items = {}
    for _, entry in ipairs(entries) do
        if show_versions then
            items[#items + 1] = entry.name .. " " .. entry.version
        else
            items[#items + 1] = entry.name
        end
    end

    if #items == 0 then
        return {
            entries = entries,
            ticker_text = "No active mods",
            loop_text = "No active mods",
            cycle = "",
            cycle_length = 0,
            scrollable = false,
            mod_count = 0
        }
    end

    local ticker_text = table.concat(items, separator)
    if show_count then
        ticker_text = tostring(#entries) .. " mods: " .. ticker_text
    end

    local cycle = ticker_text .. separator
    local repetitions = math.ceil((C.MAX_CAPTION_BYTES + #cycle) / #cycle) + 1

    return {
        entries = entries,
        ticker_text = ticker_text,
        loop_text = string.rep(cycle, repetitions),
        cycle = cycle,
        cycle_length = #cycle,
        scrollable = true,
        mod_count = #entries
    }
end

local function refresh_player_ticker(player)
    local state = get_player_state(player)
    local data = build_ticker_data(player)
    state.entries = data.entries
    state.ticker_text = data.ticker_text
    state.loop_text = data.loop_text
    state.cycle = data.cycle
    state.cycle_length = data.cycle_length
    state.scrollable = data.scrollable
    state.mod_count = data.mod_count
    state.offset = 1
    state.scroll_accumulator = 0
end

local function update_ticker_caption(player)
    local state = get_player_state(player)
    local display_mode = get_display_mode(player)
    local caption = display_mode == "docked"
        and get_ticker_caption(state, C.MAX_DOCKED_CAPTION_BYTES)
        or get_ticker_caption(state)

    if display_mode == "docked" then
        local button = get_docked_button(player)
        if button and button.valid and button.caption ~= caption then
            button.caption = caption
        end
    else
        local frame = player.gui.screen[C.GUI_FRAME_NAME]
        local label = frame and frame[C.GUI_LABEL_NAME]
        if label and label.valid and label.caption ~= caption then
            label.caption = caption
        end
    end
end

local function advance_player_ticker(player)
    local state = get_player_state(player)
    if not state.visible or not state.scrollable or state.cycle_length == 0 then
        return
    end

    local speed = get_player_setting(player, C.SCROLL_SPEED_SETTING)

    -- Accumulate progress in 1/60-character units. This is exact for the
    -- integer characters-per-second setting and avoids floating-point drift.
    state.scroll_accumulator = (state.scroll_accumulator or 0) + speed
    local steps = math.floor(state.scroll_accumulator / C.SCROLL_UPDATES_PER_SECOND)
    if steps < 1 then
        return
    end

    state.scroll_accumulator = state.scroll_accumulator
        - steps * C.SCROLL_UPDATES_PER_SECOND
    for _ = 1, steps do
        state.offset = next_utf8_offset(state.cycle, state.offset)
    end
    update_ticker_caption(player)
end

local function create_gui(player)
    local frame = player.gui.screen.add{
        type = "frame",
        name = C.GUI_FRAME_NAME
    }
    frame.style.padding = {0, 6, 0, 6}

    local label = frame.add{
        type = "label",
        name = C.GUI_LABEL_NAME,
        caption = get_ticker_caption(get_player_state(player)),
        tooltip = {"current-mods-display.floating-tooltip"}
    }
    label.style.width = get_gui_width(player)
    label.style.single_line = true
    label.drag_target = frame
end

local function destroy_gui(player)
    local frame = player.gui.screen[C.GUI_FRAME_NAME]
    if frame then
        frame.destroy()
    end
end

local function remove_docked_button(player)
    local button = get_docked_button(player)
    if button then
        button.destroy()
    end
end

local function ensure_docked_button(player)
    local button_flow = get_button_flow(player)
    local button = button_flow[C.GUI_DOCKED_BUTTON_NAME]
    local caption = get_ticker_caption(
        get_player_state(player),
        C.MAX_DOCKED_CAPTION_BYTES
    )

    if button and button.type ~= "button" then
        button.destroy()
        button = nil
    end

    if not button then
        button = button_flow.add{
            type = "button",
            name = C.GUI_DOCKED_BUTTON_NAME,
            caption = caption,
            style = mod_gui.button_style,
            tooltip = {"current-mods-display.docked-tooltip"}
        }
    else
        button.caption = caption
        button.tooltip = {"current-mods-display.docked-tooltip"}
    end

    button.style.width = get_gui_width(player)
    return button
end

local function save_gui_location(player)
    local frame = player.gui.screen[C.GUI_FRAME_NAME]
    if not frame or not frame.location then
        return
    end

    local state = get_player_state(player)
    state.loc1 = state.loc2
    state.loc2 = {x = frame.location.x, y = frame.location.y}
end

local function set_gui_location(player, x, y)
    local frame = player.gui.screen[C.GUI_FRAME_NAME]
    if not frame then
        return
    end

    frame.location = {x = x, y = y}
    save_gui_location(player)
end

local function reset_gui_location(player)
    local x = get_player_setting(player, C.X_SETTING)
    local y = get_player_setting(player, C.Y_SETTING)
    set_gui_location(player, x, y)
    set_gui_location(player, x, y)
end

local function update_shortcut_state(player, docked)
    player.set_shortcut_toggled(C.SHORTCUT_NAME, docked)
end

local function resize_gui(player)
    local width = get_gui_width(player)
    local frame = player.gui.screen[C.GUI_FRAME_NAME]
    local label = frame and frame[C.GUI_LABEL_NAME]
    if label then
        label.style.width = width
    end

    local button = get_docked_button(player)
    if button then
        button.style.width = width
    end
end

local function apply_display(player)
    local state = get_player_state(player)
    local frame = player.gui.screen[C.GUI_FRAME_NAME]

    if not get_player_setting(player, C.ENABLED_SETTING) then
        if frame then
            save_gui_location(player)
            destroy_gui(player)
        end
        remove_docked_button(player)
        state.visible = false
        update_shortcut_state(player, get_display_mode(player) == "docked")
        return
    end

    local display_mode = get_display_mode(player)
    if display_mode == "floating" then
        remove_docked_button(player)
        if not frame then
            create_gui(player)
            local saved_location = state.loc2
            if saved_location then
                set_gui_location(player, saved_location.x, saved_location.y)
                set_gui_location(player, saved_location.x, saved_location.y)
            else
                reset_gui_location(player)
            end
        else
            resize_gui(player)
        end
    else
        if frame then
            save_gui_location(player)
            destroy_gui(player)
        end
        ensure_docked_button(player)
    end

    state.visible = true
    update_shortcut_state(player, display_mode == "docked")
    update_ticker_caption(player)
end

local function init_gui(player, rebuild)
    get_player_state(player)
    if rebuild then
        save_gui_location(player)
        destroy_gui(player)
        remove_docked_button(player)
    end
    refresh_player_ticker(player)
    apply_display(player)
end

local function snap_gui(player)
    local frame = player.gui.screen[C.GUI_FRAME_NAME]
    if not frame or not frame.location then
        return
    end

    local margin = C.GUI_SNAP_MARGIN
    local x = frame.location.x
    local y = frame.location.y
    local scale = player.display_scale
    local width = (get_gui_width(player) + 12) * scale
    local height = C.GUI_HEIGHT * scale

    if x < margin then x = 0 end
    if y < margin then y = 0 end
    if x > player.display_resolution.width - margin - width then
        x = math.max(0, player.display_resolution.width - width)
    end
    if y > player.display_resolution.height - margin - height then
        y = math.max(0, player.display_resolution.height - height)
    end

    set_gui_location(player, x, y)
end

local function reposition_gui(event, player)
    if not player then
        return
    end

    local state = get_player_state(player)
    if get_display_mode(player) ~= "floating" or not state.loc1 then
        return
    end

    local previous_width = event.old_resolution.width
    local previous_height = event.old_resolution.height
    if previous_width <= 0 or previous_height <= 0 then
        return
    end

    local current_width = player.display_resolution.width
    local current_height = player.display_resolution.height
    local saved_location = state.loc1
    local x = math.floor(saved_location.x / previous_width * current_width)
    local y = math.floor(saved_location.y / previous_height * current_height)

    set_gui_location(player, x, y)
    set_gui_location(player, x, y)
end

local function on_nth_tick_scroll()
    for _, player in pairs(game.connected_players) do
        local state = storage.current_mods_display
            and storage.current_mods_display[player.name]
        if state and state.visible then
            advance_player_ticker(player)
        end
    end
end

local function on_nth_tick_hour()
    for _, player in pairs(game.connected_players) do
        local state = storage.current_mods_display
            and storage.current_mods_display[player.name]
        if state and state.visible and get_display_mode(player) == "floating" then
            snap_gui(player)
        end
    end
end

local function on_lua_shortcut(event)
    if event.prototype_name ~= C.SHORTCUT_NAME then
        return
    end

    local player = game.players[event.player_index]
    if not player then
        return
    end

    local next_mode = get_display_mode(player) == "floating" and "docked" or "floating"
    settings.get_player_settings(player)[C.MODE_SETTING] = {value = next_mode}
    apply_display(player)
end

local function on_gui_click(event)
    if not event.element or not event.element.valid then
        return
    end

    if event.element.name == C.GUI_LABEL_NAME
        and event.button == defines.mouse_button_type.right then
        reset_gui_location(game.players[event.player_index])
    end
end

local function on_gui_location_changed(event)
    if event.element and event.element.valid and event.element.name == C.GUI_FRAME_NAME then
        local player = game.players[event.player_index]
        if player and get_display_mode(player) == "floating" then
            snap_gui(player)
        end
    end
end

local function on_player_display_resolution_changed(event)
    local player = game.players[event.player_index]
    if not player then
        return
    end

    reposition_gui(event, player)
    resize_gui(player)
    if get_display_mode(player) == "floating" then
        snap_gui(player)
    end
end

local function on_runtime_mod_setting_changed(event)
    local player = game.players[event.player_index]
    if not player then
        return
    end

    if event.setting == C.INCLUDE_BUILTINS_SETTING
        or event.setting == C.SHOW_VERSIONS_SETTING
        or event.setting == C.SHOW_COUNT_SETTING
        or event.setting == C.SEPARATOR_SETTING then
        refresh_player_ticker(player)
        apply_display(player)
    elseif event.setting == C.ENABLED_SETTING or event.setting == C.MODE_SETTING then
        apply_display(player)
    elseif event.setting == C.SCROLL_SPEED_SETTING then
        get_player_state(player).scroll_accumulator = 0
    elseif event.setting == C.X_SETTING or event.setting == C.Y_SETTING then
        if get_display_mode(player) == "floating"
            and get_player_setting(player, C.ENABLED_SETTING) then
            reset_gui_location(player)
        end
    end
end

local function on_configuration_changed()
    storage.current_mods_display = storage.current_mods_display or {}
    for _, player in pairs(game.players) do
        init_gui(player, true)
    end
end

local function on_player_created(event)
    init_gui(game.players[event.player_index])
end

local function on_player_joined_game(event)
    init_gui(game.players[event.player_index])
end

script.on_init(function()
    storage.current_mods_display = {}
    for _, player in pairs(game.players) do
        init_gui(player)
    end
end)

script.on_nth_tick(C.SCROLL_UPDATE_TICKS, on_nth_tick_scroll)
script.on_nth_tick(60 * 60 * 60, on_nth_tick_hour)
script.on_configuration_changed(on_configuration_changed)
script.on_event(defines.events.on_lua_shortcut, on_lua_shortcut)
script.on_event(defines.events.on_gui_click, on_gui_click)
script.on_event(defines.events.on_gui_location_changed, on_gui_location_changed)
script.on_event(defines.events.on_player_display_resolution_changed, on_player_display_resolution_changed)
script.on_event(defines.events.on_player_created, on_player_created)
script.on_event(defines.events.on_player_joined_game, on_player_joined_game)
script.on_event(defines.events.on_runtime_mod_setting_changed, on_runtime_mod_setting_changed)

if script.active_mods["factorio-display-current-mods-tests"] then
    local function get_test_player(player_index)
        local player = game.get_player(player_index)
        if not player then
            error("Test player does not exist: " .. tostring(player_index))
        end
        return player
    end

    local function test_set_setting(player_index, setting_name, value)
        if not TEST_SETTING_ALLOWLIST[setting_name] then
            error("Setting is not exposed to the test interface: " .. tostring(setting_name))
        end
        local player = get_test_player(player_index)
        settings.get_player_settings(player)[setting_name] = {value = value}
        on_runtime_mod_setting_changed({player_index = player_index, setting = setting_name})
    end

    remote.add_interface("current-mods-display-test", {
        get_state = function(player_index)
            local player = get_test_player(player_index)
            local state = get_player_state(player)
            local player_settings = settings.get_player_settings(player)
            local frame = player.gui.screen[C.GUI_FRAME_NAME]
            local label = frame and frame[C.GUI_LABEL_NAME]
            local button = get_docked_button(player)
            local offset_byte = state.cycle and string.byte(state.cycle, state.offset)

            return {
                display_mode = get_display_mode(player),
                display_enabled = player_settings[C.ENABLED_SETTING].value,
                include_builtins = player_settings[C.INCLUDE_BUILTINS_SETTING].value,
                show_versions = player_settings[C.SHOW_VERSIONS_SETTING].value,
                show_count = player_settings[C.SHOW_COUNT_SETTING].value,
                separator = player_settings[C.SEPARATOR_SETTING].value,
                scroll_speed = player_settings[C.SCROLL_SPEED_SETTING].value,
                floating_visible = frame ~= nil and frame.valid or false,
                floating_caption = label and label.caption or nil,
                floating_single_line = label and label.style.single_line or false,
                floating_drag_target_matches = label ~= nil and label.drag_target == frame,
                floating_width = label and label.style.minimal_width or nil,
                floating_x = frame and frame.location and frame.location.x or nil,
                floating_y = frame and frame.location and frame.location.y or nil,
                docked_visible = button ~= nil and button.valid or false,
                docked_caption = button and button.caption or nil,
                docked_width = button and button.style.minimal_width or nil,
                docked_button_type = button and button.type or nil,
                docked_button_in_mod_gui = button ~= nil and button.parent == get_button_flow(player),
                shortcut_toggled = player.is_shortcut_toggled(C.SHORTCUT_NAME),
                shortcut_available = player.is_shortcut_available(C.SHORTCUT_NAME),
                saved_x = state.loc2 and state.loc2.x or nil,
                saved_y = state.loc2 and state.loc2.y or nil,
                ticker_text = state.ticker_text,
                ticker_caption = get_display_mode(player) == "docked"
                    and get_ticker_caption(state, C.MAX_DOCKED_CAPTION_BYTES)
                    or get_ticker_caption(state),
                mod_count = state.mod_count,
                entries = state.entries,
                offset = state.offset,
                scroll_accumulator = state.scroll_accumulator or 0,
                cycle_length = state.cycle_length,
                scrollable = state.scrollable,
                ticker_offset_is_utf8_boundary = not offset_byte
                    or offset_byte < 128
                    or offset_byte >= 192
            }
        end,

        set_display_mode = function(player_index, mode)
            if mode ~= "floating" and mode ~= "docked" then
                error("Invalid display mode: " .. tostring(mode))
            end
            local player = get_test_player(player_index)
            settings.get_player_settings(player)[C.MODE_SETTING] = {value = mode}
            on_runtime_mod_setting_changed({player_index = player_index, setting = C.MODE_SETTING})
        end,

        set_display_enabled = function(player_index, enabled)
            if type(enabled) ~= "boolean" then
                error("Display-enabled value must be a boolean")
            end
            local player = get_test_player(player_index)
            settings.get_player_settings(player)[C.ENABLED_SETTING] = {value = enabled}
            on_runtime_mod_setting_changed({player_index = player_index, setting = C.ENABLED_SETTING})
        end,

        set_setting = test_set_setting,

        toggle_shortcut = function(player_index)
            on_lua_shortcut({prototype_name = C.SHORTCUT_NAME, player_index = player_index})
        end,

        move_floating = function(player_index, x, y)
            local player = get_test_player(player_index)
            if get_display_mode(player) ~= "floating" then
                error("Cannot move the display while it is not floating")
            end
            set_gui_location(player, x, y)
        end,

        snap_floating = function(player_index)
            snap_gui(get_test_player(player_index))
        end,

        reset_position = function(player_index)
            reset_gui_location(get_test_player(player_index))
        end,

        advance_ticker = function(player_index, ticks)
            local player = get_test_player(player_index)
            ticks = math.floor(ticks or 1)
            if ticks < 1 or ticks > 3600 then
                error("Ticker test tick count must be between 1 and 3600")
            end
            for _ = 1, ticks do
                advance_player_ticker(player)
            end
        end,

        profile_advance_ticker = function(player_index, iterations)
            local player = get_test_player(player_index)
            iterations = math.floor(iterations or 1000)
            if iterations < 1 or iterations > 5000 then
                error("Profiler iteration count must be between 1 and 5000")
            end

            local profiler = helpers.create_profiler()
            for _ = 1, iterations do
                advance_player_ticker(player)
            end
            profiler.stop()
            profiler.divide(iterations)
            log({
                "",
                "[Current Mods Display performance] advance_player_ticker average per call (",
                iterations,
                " game-tick calls): ",
                profiler
            })
        end
    })
end
