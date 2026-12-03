data:extend({
    {
        type = "int-setting",
        name = "current-mods-display-x",
        setting_type = "runtime-per-user",
        minimum_value = 0,
        default_value = 0,
        order = "a"
    },
    {
        type = "int-setting",
        name = "current-mods-display-y",
        setting_type = "runtime-per-user",
        minimum_value = 0,
        default_value = 0,
        order = "b"
    },
    {
        type = "bool-setting",
        name = "current-mods-display-enabled",
        setting_type = "runtime-per-user",
        default_value = true,
        order = "c"
    },
    {
        type = "string-setting",
        name = "current-mods-display-mode",
        setting_type = "runtime-per-user",
        default_value = "floating",
        allowed_values = {"floating", "docked"},
        order = "d"
    },
    {
        type = "bool-setting",
        name = "current-mods-display-include-builtins",
        setting_type = "runtime-per-user",
        default_value = false,
        order = "e"
    },
    {
        type = "bool-setting",
        name = "current-mods-display-show-versions",
        setting_type = "runtime-per-user",
        default_value = true,
        order = "f"
    },
    {
        type = "bool-setting",
        name = "current-mods-display-show-count",
        setting_type = "runtime-per-user",
        default_value = false,
        order = "g"
    },
    {
        type = "string-setting",
        name = "current-mods-display-separator",
        setting_type = "runtime-per-user",
        default_value = "bullet",
        allowed_values = {"bullet", "pipe", "slash", "comma"},
        order = "h"
    },
    {
        type = "int-setting",
        name = "current-mods-display-scroll-speed",
        setting_type = "runtime-per-user",
        minimum_value = 1,
        maximum_value = 20,
        default_value = 6,
        order = "i"
    }
})
