local MOD_NAME = "factorio-display-current-mods"
local TEST_MOD_NAME = "factorio-display-current-mods-tests"
local TEST_INTERFACE = "current-mods-display-test"

local assertions = 0
local offset_before_wait = nil

local function assert_equal(actual, expected, description)
    if actual ~= expected then
        error(
            description
                .. " (expected "
                .. tostring(expected)
                .. ", got "
                .. tostring(actual)
                .. ")"
        )
    end

    assertions = assertions + 1
    log("[FCM-TEST] PASS: " .. description)
end

local function assert_true(actual, description)
    assert_equal(actual, true, description)
end

local function assert_contains(value, fragment, description)
    assert_true(
        type(value) == "string" and string.find(value, fragment, 1, true) ~= nil,
        description
    )
end

local function get_state(player)
    return remote.call(TEST_INTERFACE, "get_state", player.index)
end

local function set_mode(player, mode)
    remote.call(TEST_INTERFACE, "set_display_mode", player.index, mode)
end

local function set_enabled(player, enabled)
    remote.call(TEST_INTERFACE, "set_display_enabled", player.index, enabled)
end

local function set_setting(player, name, value)
    remote.call(TEST_INTERFACE, "set_setting", player.index, name, value)
end

local function run_initial_tests()
    local player = game.get_player(1)
    assert_true(player ~= nil, "runtime scenario starts with a player")
    assert_true(script.active_mods[MOD_NAME] ~= nil, "Current Mods Display is loaded")
    assert_true(script.active_mods[TEST_MOD_NAME] ~= nil, "runtime test mod is loaded")
    assert_true(remote.interfaces[TEST_INTERFACE] ~= nil, "test-only interface is registered")

    local state = get_state(player)
    assert_equal(state.display_mode, "floating", "default display mode is floating")
    assert_equal(state.display_enabled, true, "display is enabled by default")
    assert_equal(state.floating_visible, true, "floating ticker is created")
    assert_equal(state.docked_visible, false, "floating mode has no docked button")
    assert_equal(state.floating_single_line, true, "floating ticker uses a single-line label")
    assert_equal(state.floating_drag_target_matches, true, "floating ticker retains its drag target")
    assert_true(state.floating_width >= 240, "floating ticker has a fixed usable width")
    assert_true(state.scrollable, "active mod list is scrollable")
    assert_true(state.mod_count >= 2, "at least the display mod and test mod are listed")

    assert_contains(
        state.ticker_text,
        MOD_NAME .. " " .. script.active_mods[MOD_NAME],
        "ticker includes the display mod and its active version"
    )
    assert_contains(
        state.ticker_text,
        TEST_MOD_NAME .. " " .. script.active_mods[TEST_MOD_NAME],
        "ticker includes the test mod and its active version"
    )

    local expected_mod_count = 0
    for name, version in pairs(script.active_mods) do
        if name ~= "base" and name ~= "core" and name ~= "space-age"
            and name ~= "quality" and name ~= "elevated-rails" and name ~= "recycler" then
            expected_mod_count = expected_mod_count + 1
            local found = false
            for _, entry in ipairs(state.entries) do
                if entry.name == name and entry.version == version then
                    found = true
                    break
                end
            end
            assert_true(found, "active mod and exact version are present: " .. name)
        end
    end
    assert_equal(state.mod_count, expected_mod_count, "ticker includes every non-built-in active mod")

    for index = 2, #state.entries do
        assert_true(
            string.lower(state.entries[index - 1].name) <= string.lower(state.entries[index].name),
            "active mod names are sorted alphabetically at index " .. index
        )
        assert_equal(
            state.entries[index].version,
            script.active_mods[state.entries[index].name],
            "entry version matches Factorio's active-mod data"
        )
    end
    assert_true(state.shortcut_available, "shortcut is available to the player")

    for _, builtin_name in ipairs({
        "base", "core", "space-age", "quality", "elevated-rails", "recycler"
    }) do
        local version = script.active_mods[builtin_name]
        if version then
            assert_true(
                not string.find(state.ticker_text, builtin_name .. " " .. version, 1, true),
                "built-in mod is excluded by default: " .. builtin_name
            )
        end
    end

    assert_equal(state.show_versions, true, "versions are shown by default")
    assert_equal(state.include_builtins, false, "built-in mods are excluded by default")
    assert_equal(state.show_count, false, "mod count is hidden by default")
    assert_equal(state.separator, "bullet", "bullet is the default separator")
    assert_equal(state.scroll_speed, 6, "default ticker speed is six characters per second")

    set_setting(player, "current-mods-display-include-builtins", true)
    state = get_state(player)
    for _, builtin_name in ipairs({
        "base", "core", "space-age", "quality", "elevated-rails", "recycler"
    }) do
        local version = script.active_mods[builtin_name]
        if version then
            assert_contains(
                state.ticker_text,
                builtin_name .. " " .. version,
                "built-in mod can be included: " .. builtin_name
            )
        end
    end

    set_setting(player, "current-mods-display-show-versions", false)
    state = get_state(player)
    assert_true(
        not string.find(state.ticker_text, MOD_NAME .. " " .. script.active_mods[MOD_NAME], 1, true),
        "versions can be hidden"
    )

    set_setting(player, "current-mods-display-show-versions", true)
    set_setting(player, "current-mods-display-show-count", true)
    state = get_state(player)
    assert_true(
        string.sub(state.ticker_text, 1, #tostring(state.mod_count) + 6)
            == tostring(state.mod_count) .. " mods:",
        "mod count can be displayed"
    )

    set_setting(player, "current-mods-display-separator", "pipe")
    state = get_state(player)
    assert_contains(state.ticker_text, " | ", "separator can be changed")

    set_setting(player, "current-mods-display-include-builtins", false)
    set_setting(player, "current-mods-display-show-count", false)
    set_setting(player, "current-mods-display-separator", "bullet")
    set_setting(player, "current-mods-display-show-versions", true)

    local player_settings = settings.get_player_settings(player)
    local default_x = player_settings["current-mods-display-x"].value
    local default_y = player_settings["current-mods-display-y"].value

    remote.call(TEST_INTERFACE, "move_floating", player.index, 1, 1)
    remote.call(TEST_INTERFACE, "snap_floating", player.index)
    state = get_state(player)
    assert_equal(state.floating_x, 0, "floating window snaps to the left edge")
    assert_equal(state.floating_y, 0, "floating window snaps to the top edge")

    remote.call(
        TEST_INTERFACE,
        "move_floating",
        player.index,
        player.display_resolution.width + 100,
        player.display_resolution.height + 100
    )
    remote.call(TEST_INTERFACE, "snap_floating", player.index)
    state = get_state(player)
    local max_x = math.max(
        0,
        player.display_resolution.width - (state.floating_width + 12) * player.display_scale
    )
    local max_y = math.max(
        0,
        player.display_resolution.height - 28 * player.display_scale
    )
    assert_true(state.floating_x <= max_x, "floating window snaps inside the right screen edge")
    assert_true(state.floating_y <= max_y, "floating window snaps inside the bottom screen edge")

    remote.call(TEST_INTERFACE, "move_floating", player.index, default_x + 123, default_y + 45)
    state = get_state(player)
    assert_equal(state.saved_x, default_x + 123, "floating position is saved after movement")
    assert_equal(state.saved_y, default_y + 45, "floating position saves both coordinates")

    set_mode(player, "docked")
    state = get_state(player)
    assert_equal(state.display_mode, "docked", "setting switches to docked mode")
    assert_equal(state.floating_visible, false, "docked mode removes the floating frame")
    assert_equal(state.docked_visible, true, "docked mode creates a button")
    assert_equal(state.docked_button_type, "button", "docked ticker uses a button")
    assert_equal(state.docked_button_in_mod_gui, true, "docked ticker is in the native mod GUI flow")
    assert_equal(state.docked_caption, state.ticker_caption, "docked button displays the ticker")
    assert_true(
        #state.docked_caption <= 80,
        "docked button caption is bounded to a single-line width"
    )
    assert_equal(state.shortcut_toggled, true, "shortcut is toggled in docked mode")

    remote.call(TEST_INTERFACE, "toggle_shortcut", player.index)
    state = get_state(player)
    assert_equal(state.display_mode, "floating", "shortcut switches docked to floating")
    assert_equal(state.floating_visible, true, "shortcut restores the floating ticker")
    assert_equal(state.docked_visible, false, "shortcut removes the docked button")
    assert_equal(state.floating_x, default_x + 123, "floating position survives docking")
    assert_equal(state.floating_y, default_y + 45, "floating position survives docking on both axes")

    remote.call(TEST_INTERFACE, "reset_position", player.index)
    state = get_state(player)
    assert_equal(state.saved_x, default_x, "position reset restores configured x")
    assert_equal(state.saved_y, default_y, "position reset restores configured y")

    set_mode(player, "docked")
    set_enabled(player, false)
    state = get_state(player)
    assert_equal(state.display_enabled, false, "hide setting disables the display")
    assert_equal(state.display_mode, "docked", "hiding preserves docked mode")
    assert_equal(state.floating_visible, false, "hidden docked mode has no floating frame")
    assert_equal(state.docked_visible, false, "hidden docked mode has no button")
    assert_equal(state.shortcut_toggled, true, "hidden docked mode retains shortcut state")

    set_enabled(player, true)
    state = get_state(player)
    assert_equal(state.docked_visible, true, "show setting restores docked ticker")

    set_mode(player, "floating")
    set_enabled(player, false)
    state = get_state(player)
    assert_equal(state.floating_visible, false, "hidden floating mode removes the frame")
    assert_equal(state.docked_visible, false, "hidden floating mode has no docked button")
    assert_equal(state.shortcut_toggled, false, "hidden floating mode retains floating shortcut state")

    set_enabled(player, true)
    state = get_state(player)
    assert_equal(state.floating_visible, true, "show setting restores floating ticker")

    set_setting(player, "current-mods-display-scroll-speed", 6)
    local initial_scroll_state = get_state(player)
    local initial_offset = initial_scroll_state.offset
    local initial_caption = initial_scroll_state.floating_caption

    remote.call(TEST_INTERFACE, "advance_ticker", player.index, 9)
    state = get_state(player)
    assert_equal(state.offset, initial_offset, "six-character speed does not advance before ten 60 Hz ticks")
    assert_equal(state.scroll_accumulator, 54, "fractional character progress accumulates exactly")
    assert_equal(state.floating_caption, initial_caption, "GUI caption stays unchanged between character steps")

    remote.call(TEST_INTERFACE, "advance_ticker", player.index, 1)
    state = get_state(player)
    assert_true(state.offset ~= initial_offset, "six-character speed advances on the tenth 60 Hz tick")
    assert_equal(state.scroll_accumulator, 0, "accumulator resets exactly after a character step")
    assert_true(state.floating_caption ~= initial_caption, "GUI caption updates when a character step is due")

    local first_step_offset = state.offset
    local first_step_caption = state.floating_caption
    remote.call(TEST_INTERFACE, "advance_ticker", player.index, 9)
    state = get_state(player)
    assert_equal(state.offset, first_step_offset, "next character waits for another ten ticks")
    assert_equal(state.floating_caption, first_step_caption, "GUI caption is not rewritten between steps")

    remote.call(TEST_INTERFACE, "advance_ticker", player.index, 1)
    state = get_state(player)
    assert_true(state.offset ~= first_step_offset, "subsequent character step uses the same ten-tick interval")

    set_setting(player, "current-mods-display-scroll-speed", 1)
    local slow_speed_offset = get_state(player).offset
    remote.call(TEST_INTERFACE, "advance_ticker", player.index, 59)
    state = get_state(player)
    assert_equal(state.offset, slow_speed_offset, "minimum speed waits for sixty ticks")
    assert_equal(state.scroll_accumulator, 59, "minimum speed retains fifty-nine sixtieths of progress")
    remote.call(TEST_INTERFACE, "advance_ticker", player.index, 1)
    state = get_state(player)
    assert_true(state.offset ~= slow_speed_offset, "minimum speed advances on the sixtieth tick")

    set_setting(player, "current-mods-display-scroll-speed", 20)
    local fast_speed_offset = get_state(player).offset
    remote.call(TEST_INTERFACE, "advance_ticker", player.index, 2)
    state = get_state(player)
    assert_equal(state.offset, fast_speed_offset, "maximum speed waits for its third tick")
    assert_equal(state.scroll_accumulator, 40, "maximum speed accumulates two exact tick increments")
    remote.call(TEST_INTERFACE, "advance_ticker", player.index, 1)
    state = get_state(player)
    assert_true(state.offset ~= fast_speed_offset, "maximum speed advances every third tick")

    set_setting(player, "current-mods-display-scroll-speed", 6)
    remote.call(TEST_INTERFACE, "profile_advance_ticker", player.index, 1000)
    state = get_state(player)
    assert_true(state.ticker_offset_is_utf8_boundary, "ticker offset never splits a UTF-8 character")

    set_mode(player, "docked")
    state = get_state(player)
    offset_before_wait = state.offset
    log("[FCM-TEST] Initial runtime checks complete; waiting for scheduled ticker updates.")
end

local function run_tick_update_tests()
    local player = game.get_player(1)
    local state = get_state(player)

    assert_equal(state.display_mode, "docked", "test finishes the interval in docked mode")
    assert_true(state.offset ~= offset_before_wait, "scheduled ticker updates advance the offset")
    assert_equal(state.docked_caption, state.ticker_caption, "docked button caption follows the ticker")
    assert_true(state.docked_caption ~= nil and #state.docked_caption > 0, "docked ticker remains populated")

    log("[FCM-TEST] PASS: " .. assertions .. " runtime assertions completed")
    script.finish_test(true)
end

script.on_event(defines.events.on_tick, function(event)
    if event.tick == 1 then
        local ok, error_message = pcall(run_initial_tests)
        if not ok then
            log("[FCM-TEST] FAIL: " .. tostring(error_message))
            script.finish_test(false)
        end
    elseif event.tick == 61 then
        local ok, error_message = pcall(run_tick_update_tests)
        if not ok then
            log("[FCM-TEST] FAIL: " .. tostring(error_message))
            script.finish_test(false)
        end
    elseif event.tick == 240 then
        log("[FCM-TEST] FAIL: runtime scenario timed out")
        script.finish_test(false)
    end
end)
