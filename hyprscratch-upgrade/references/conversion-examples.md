# Hyprscratch Conversion Examples

## Old Format → New Format Examples

### Simple Terminal Scratchpad
**Old:**
```bash
bind = Alt, Space, exec, hyprscratch toggle terminal "[float;size 99.7% 97.6%;move 0.17% 0.17%] kitty --title terminal -e tmux new-session -A -s main"
```

**New Config:**
```hyprlang
terminal {
    command = kitty --title terminal -e tmux new-session -A -s main
    title = terminal
    options = eager
    rules = float;size 99.7% 97.6%;move 0.17% 0.17%
}
```

**New Keybind:**
```bash
bind = Alt, Space, exec, hyprscratch toggle terminal
```

### Application with Complex Command
**Old:**
```bash
bind = Super, M, exec, hyprscratch toggle Mattermost "brave --profile-directory=\"Profile 0\" --app-id=fjfnihdkbmkholglpghpnmnbijmeedij --remote-debugging-port=9222"
```

**New Config:**
```hyprlang
Mattermost {
    command = brave --profile-directory="Profile 0" --app-id=fjfnihdkbmkholglpghpnmnbijmeedij --remote-debugging-port=9222
    title = Mattermost
    options =
    rules =
}
```

**New Keybind:**
```bash
bind = Super, M, exec, hyprscratch toggle Mattermost
```

### Centered Window
**Old:**
```bash
bind = Super, b, exec, hyprscratch toggle btop "[float;size 92% 92%;center] kitty --title btop -e btop"
```

**New Config:**
```hyprlang
btop {
    command = kitty --title btop -e btop
    title = btop
    options =
    rules = float;size 92% 92%;center
}
```

**New Keybind:**
```bash
bind = Super, b, exec, hyprscratch toggle btop
```

## Pattern Matching

**Keybind Pattern:**
```
bind = [KEYS], exec, hyprscratch toggle "[RULES] [COMMAND]"
```

**Config Pattern:**
```hyprlang
[NAME] {
    command = [COMMAND]
    title = [TITLE from toggle]
    options = [eager if auto-start, else empty]
    rules = [RULES without brackets]
}
```

**New Keybind Pattern:**
```bash
bind = [KEYS], exec, hyprscratch toggle [NAME]
```

## Common Window Rules Translation

| Old (in brackets) | New (in rules field) |
|-------------------|----------------------|
| `[float;size 92% 92%;center]` | `rules = float;size 92% 92%;center` |
| `[float;size 400px 600px;move 100%-400px 100%-710px]` | `rules = float;size 400px 600px;move 100%-400px 100%-710px` |
| `[float;size 49% 98%;move 34% 1%]` | `rules = float;size 49% 98%;move 34% 1%` |

## Name Conversion Rules

- Spaces in titles become underscores in config names
- Special characters are preserved in titles but config names should be alphanumeric with underscores only
- Examples:
  - "Jitsi Meet" → `Jitsi_Meet`
  - "YouTube Music" → `YouTube_Music`
  - "AI Studio Profile 0" → `AI_Studio_Profile_0`