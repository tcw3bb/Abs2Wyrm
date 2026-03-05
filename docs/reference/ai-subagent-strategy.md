# Calling AI Subagents

> Note: This file contains legacy examples from an older project.
> For Abs2Wyrm MiniMax M2.5 execution, use `subagents.md` at repo root.

This project supports spawning AI subagents for development using OpenCode CLI with various AI models.

## Available Models

Check available models with: `opencode models`

**Recommended models for subagents:**
1. **OpenCode MiniMax M2.5 Free** - `opencode/minimax-m2.5-free`
   - Fast, reliable, good for code generation
   - Free tier available

2. **Chutes MiniMax M2.1 TEE** - `chutes/MiniMaxAI/MiniMax-M2.5-TEE`
   - Production-grade alternative



## How Primary Agents Spawn MiniMax Subagents

### ✅ CORRECT Method: Use Bash Tool with Echo + Pipe

When the **primary agent** (Claude/OpenCode) needs to spawn a MiniMax subagent, use the bash tool with piped input:

```bash
cd /mnt/c/BarTabAIv2 && echo "Your detailed task prompt here" | opencode run -m opencode/minimax-m2.5-free
```

**Why this works:**
- Primary agent executes bash command (has permission)
- Subagent receives prompt via stdin (non-interactive)
- Subagent can request Read/Edit/Write permissions (auto-approved in this context)
- Subagent **CANNOT** request Bash permissions (will auto-reject)
- Output streams back to primary agent for verification

### ❌ INCORRECT Method: Using Task Tool

```bash
# ❌ DON'T DO THIS - spawns Claude subagent, not MiniMax
task(prompt="...", subagent_type="general")
```

The `task` tool spawns **OpenCode's built-in agents** (likely Claude-based), NOT MiniMax models.

## Permission Model

⚠️ **CRITICAL**: Subagents spawned via echo+pipe have LIMITED permissions:
- ✅ **CAN** use: Read, Write, Edit, Glob, Grep
- ❌ **CANNOT** use: Bash (auto-rejected)
- Solution: Primary agent runs bash commands to verify work

## Practical Example

### Spawning a MiniMax Subagent from Primary Agent

```bash
cd /mnt/c/BarTabAIv2 && echo "**Task: Add Settings Menu Item to System Tray**

**Context:**
You are working on BarTabAI Flutter v2. A settings feature has been implemented. You need to add a Settings menu item to the system tray.

**Files to modify:**
1. lib/utils/tray_helper.dart - Add Settings menu item
2. lib/main.dart - Add settings callback

**Requirements:**
1. Read lib/utils/tray_helper.dart to understand current menu structure
2. Add a 'Settings...' menu item after 'Show' but before 'Exit'
3. The menu item should call a callback function onSettings
4. Read lib/main.dart and add onSettings parameter
5. Follow existing patterns for Show menu item
6. Ensure code follows Flutter best practices

**Implementation Steps:**
1. Read tray_helper.dart
2. Add Settings MenuItem with callback
3. Read main.dart and find TrayHelper initialization
4. Add onSettings parameter and wire to settings dialog
5. Report what changes were made

**Code must be secure, simple, and follow project patterns.**" | opencode run -m opencode/minimax-m2.5-free
```

### After Subagent Completes

Primary agent should:
1. **Verify changes** - Read modified files to confirm correctness
2. **Run tests** - Execute `flutter analyze`, `flutter test` via bash
3. **Update todos** - Mark task as completed
4. **Report to user** - Summarize what was done

## What Does NOT Work

### 🚫 Background Execution
```bash
# ❌ This FAILS - agent cannot prompt for approval in background
nohup opencode run -m opencode/minimax-m2.5-free "Task" > log.txt 2>&1 &
```

### 🚫 Interactive Mode from Primary Agent
```bash
# ❌ This FAILS - primary agent cannot interact with subagent prompts
opencode run -m opencode/minimax-m2.5-free "Your prompt here"
```

### 🚫 Bash Commands in Subagent
```bash
# ❌ Subagent cannot run bash commands (auto-rejected)
# If task requires bash, primary agent must do it
```

## Recommended Strategy

### Sequential Execution from Primary Agent

Primary agent spawns subagents **one at a time** using bash+echo+pipe, verifies each completes successfully before spawning the next.

**Example workflow:**
```bash
# Subagent 1: Update TrayHelper
cd /mnt/c/BarTabAIv2 && echo "Task prompt..." | opencode run -m opencode/minimax-m2.5-free

# Primary agent verifies
flutter analyze lib/main.dart

# Subagent 2: Update Documentation (non-overlapping files)
cd /mnt/c/BarTabAIv2 && echo "Task prompt..." | opencode run -m opencode/minimax-m2.5-free

# Primary agent verifies
cat TROUBLESHOOT.md | grep "Settings"
```

### Parallel Execution (Multiple Subagents)

Primary agent can spawn multiple subagents **in parallel** if:
- ✅ Tasks work on **different files** (no conflicts)
- ✅ Tasks are **independent** (no shared state)
- ✅ Primary agent has capacity to spawn multiple bash processes

**Example: Spawn 2 subagents in parallel**
```bash
# Both run simultaneously if using parallel bash tool calls
cd /mnt/c/BarTabAIv2 && echo "Update TrayHelper..." | opencode run -m opencode/minimax-m2.5-free &
cd /mnt/c/BarTabAIv2 && echo "Update Documentation..." | opencode run -m opencode/minimax-m2.5-free &
wait
```

⚠️ **Warning**: Parallel execution is advanced and can cause issues. Sequential is safer.

## Best Practices

### ✅ DO:

1. **Use bash+echo+pipe from primary agent**
   ```bash
   echo "prompt" | opencode run -m opencode/minimax-m2.5-free
   ```

2. **Assign non-overlapping file scopes**
   - Subagent 1: lib/utils/tray_helper.dart
   - Subagent 2: TROUBLESHOOT.md
   - (No conflicts)

3. **Include full context in prompt**
   - File paths to read/modify
   - Expected behavior
   - Code patterns to follow
   - Success criteria

4. **Primary agent verifies subagent work**
   - Read modified files
   - Run tests (flutter analyze, flutter test)
   - Check for regressions

5. **Timeout safety**
   - Set reasonable timeouts (60-300 seconds)
   - Handle subagent failures gracefully

### ❌ DON'T:

1. **Don't use `task` tool for MiniMax agents**
   - That spawns Claude subagents, not MiniMax

2. **Don't assign same files to multiple agents**
   - Causes merge conflicts and overwrites

3. **Don't expect subagents to run bash commands**
   - Bash requests auto-reject
   - Primary agent must run tests/verification

4. **Don't use background execution (`&` and `nohup`)**
   - Permission prompts fail silently

5. **Don't skip verification**
   - Always read files and run tests after subagent completes

## Troubleshooting

### Subagent doesn't modify files
- **Cause**: Bash permission auto-rejected
- **Solution**: Subagent should use Read/Edit/Write tools, not bash commands

### Subagent output says "permission requested: bash; auto-rejecting"
- **Expected behavior**: Subagent tried to run bash (not allowed)
- **Solution**: Ignore if files were modified correctly; primary agent runs bash verification

### Multiple subagents conflict
- **Cause**: Both modified same file
- **Solution**: Use sequential execution OR assign non-overlapping file scopes

### Subagent times out
- **Cause**: Task too complex or model overloaded
- **Solution**: Increase timeout OR break task into smaller subtasks

## Real-World Example: Settings Feature Implementation

**Completed February 17, 2026** - Settings dialog UI for BarTabAI v2

**Subagent used:**
```bash
cd /mnt/c/BarTabAIv2 && echo "**Task: Add Settings Menu Item...**" | opencode run -m opencode/minimax-m2.5-free
```

**Subagent actions:**
- ✅ Read lib/utils/tray_helper.dart
- ✅ Read lib/main.dart
- ✅ Edit lib/main.dart (added _showSettings method)
- ✅ Edit lib/main.dart (added 'settings' case to menu handler)
- ❌ Tried to run `flutter analyze` (bash auto-rejected)

**Primary agent verification:**
```bash
flutter analyze lib/main.dart  # Passed with 0 errors
```

**Result**: Subagent successfully completed file modifications; primary agent verified correctness.
