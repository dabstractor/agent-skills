# Agent Skills

A collection of Claude skills for specialized workflows and automation.

## About

This repository contains specialized skills that extend Claude's capabilities with domain-specific knowledge, workflows, and tools. Each skill is self-contained and designed to handle specific tasks efficiently.

## Skills

### hyprscratch-upgrade
Converts Hyprscratch configurations from old inline command format to new configuration file format. Handles conversion of multiple scratchpads with window rules while maintaining all functionality.

**Usage:** Triggered when Claude encounters hyprscratch keybinds using `exec, hyprscratch toggle TITLE "COMMAND"` syntax that need conversion to the new structured format.

## Repository Structure

```
agent-skills/
├── README.md                    # This file
├── skill-name/                  # Individual skill directories
│   ├── SKILL.md                # Required: Main skill documentation
│   ├── scripts/                 # Optional: Executable code
│   ├── references/              # Optional: Documentation and reference material
│   └── assets/                  # Optional: Templates and output files
└── .skill/                     # Optional: Packaged .skill files
```

## Adding Skills

Skills should follow the [Claude Agent SDK skill guidelines](https://docs.anthropic.com/claude/docs/agent-sdk/skills):

1. Each skill must have a `SKILL.md` file with proper YAML frontmatter
2. Skills should be concise and focused on specific capabilities
3. Include examples and clear usage instructions
4. Test skills thoroughly before adding to repository

### Making a skill available on this machine

Create the skill here in `~/projects/agent-skills/<name>/`, then link it:

```
skilldozer --link ~/projects/agent-skills/<name>
```

That is the only step. It symlinks into `~/.local/share/skilldozer/skills/`
(on demand). Do NOT symlink into `~/.pi/agent/skills/` — that directory
loads into every Pi agent session.

## Installation

To use these skills with Claude Code:

1. Clone this repository
2. Add the repository path to your Claude configuration
3. Skills will be automatically detected and loaded based on their descriptions

## Contributing

When adding new skills:
- Follow the established directory structure
- Ensure skills have proper validation
- Include comprehensive documentation
- Test skills with real-world scenarios