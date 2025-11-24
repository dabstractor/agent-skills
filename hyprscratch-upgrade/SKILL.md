---
name: hyprscratch-upgrade
description: Converts Hyprscratch configurations from old inline command format to new configuration file format. Use when user has old hyprscratch keybinds using `exec, hyprscratch toggle TITLE "COMMAND"` syntax and needs to upgrade to new hyprscratch.conf structured format. Handles conversion of multiple scratchpads with window rules, maintains all functionality while using cleaner `exec, hyprscratch toggle NAME` syntax with centralized configuration.
---

# Hyprscratch Configuration Upgrade

## Quick Start

To convert hyprscratch configuration from old inline format to new configuration file format:

1. Read existing `custom/hyprscratch.conf` file
2. Create `~/.config/hypr/hyprscratch.conf` with structured scratchpad definitions
3. Update keybinds to use new `exec, hyprscratch toggle NAME` syntax
4. Remove `eager` from global daemon_options, add only to specific scratchpads that should auto-start

## Step-by-Step Process

1. **Analyze Existing Configuration**
   - Read current hyprscratch keybind file (usually `custom/hyprscratch.conf`)
   - Identify all `bind = ... exec, hyprscratch toggle ...` lines
   - Extract title, command, and window rules for each scratchpad

2. **Create New Configuration File**
   - Create `~/.config/hypr/hyprscratch.conf`
   - Set `daemon_options = clean` (NOT `clean eager` to avoid spawning all windows)
   - For each scratchpad, create a named block with:
     ```hyprlang
     name {
         command = [full command from bind]
         title = [title from bind]
         options = [specific options like eager if auto-start needed]
         rules = [window rules from brackets, semicolon separated]
     }
     ```

3. **Convert Keybinds**
   - Replace all keybinds from: `bind = KEY, exec, hyprscratch toggle "TITLE" "COMMAND"`
   - To: `bind = KEY, exec, hyprscratch toggle NAME`
   - Ensure `exec` is present in all new keybinds (critical syntax requirement)

4. **Handle Special Cases**
   - Replace spaces in names with underscores for configuration file names
   - Handle quotes and special characters properly in commands
   - Preserve window rules exactly (size, position, floating, centering)

## Important Notes & Edge Cases

- **CRITICAL**: Always include `exec` in new keybinds: `bind = KEY, exec, hyprscratch toggle NAME`
- **DAEMON OPTIONS**: Use `clean` only, NOT `clean eager` unless user wants all windows to spawn
- **EAGER OPTION**: Add `options = eager` only to scratchpads that should auto-start (typically just terminal)
- **WINDOW RULES**: Convert bracket notation `[rule1;rule2]` to `rules = rule1;rule2` in config
- **NAME VALIDATION**: Configuration names cannot contain spaces - use underscores
- **TITLE MATCHING**: The `title` field must match the exact window title that appears in `hyprctl clients`
- **COMMAND PRESERVATION**: Keep exact commands including all quotes, profile directories, and flags

## Validation & Testing

1. **Syntax Validation**
   - Ensure all keybinds have `exec` keyword
   - Verify configuration file syntax is correct
   - Check that all referenced scratchpad names exist in config

2. **Functional Testing**
   - Test each keybind individually
   - Verify window sizing and positioning matches original
   - Confirm only eager-configured scratchpads spawn on startup

## Troubleshooting

**All windows spawn at once**: Remove `eager` from global daemon_options, add only to specific scratchpads

**Keybinds don't work**: Ensure `exec` is present in all bind commands

**Windows don't hide/show**: Verify title field matches actual window title exactly

**Configuration errors**: Check syntax of hyprscratch.conf file, ensure proper semicolon separation in rules

**Window positioning wrong**: Verify rules are converted correctly from bracket format to rules field