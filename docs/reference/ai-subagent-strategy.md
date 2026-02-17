# Calling AI Subagents

This project supports spawning AI subagents for parallel development using OpenCode CLI with MiniMax M2.1 models.

## Available Models

1. **Chutes MiniMax M2.1 TEE** (2 instances available)
   - Model: `chutes/MiniMaxAI/MiniMax-M2.1-TEE`
   - Fast, reliable, good for code generation

2. **NanoGPT MiniMax M2.1** (2 instances available)
   - Model: `nano-gpt/minimax/minimax-m2.1`
   - Alternative provider, same model family

## Permission Model

⚠️ **CRITICAL**: OpenCode agents require **interactive approval** for bash commands and file operations.

### Approach 1: Interactive Mode (Recommended for single agent)
```bash
# Agent runs interactively and prompts for approval
opencode run -m chutes/MiniMaxAI/MiniMax-M2.1-TEE "Your prompt here"
```

### Approach 2: Piped Input with Echo (Non-interactive, limited)
```bash
# Agent runs non-interactively but CANNOT execute bash/write files without approval
echo "Your prompt here" | opencode run -m chutes/MiniMaxAI/MiniMax-M2.1-TEE
```

### Approach 3: Custom Agents with Pre-approved Permissions (Advanced)
```bash
# Create a custom agent with bash permissions pre-approved
cd ~/code/audiobook-storygraph
opencode agent create \
  --path ./.claude/agents/sync-worker.md \
  --description "Sync service worker with auto-approved tools" \
  --mode subagent \
  --tools "bash,read,write,edit,glob" \
  --model chutes/MiniMaxAI/MiniMax-M2.1-TEE

# Use the custom agent
opencode run --agent sync-worker "Your prompt here"
```

## What Does NOT Work

🚫 **Background Execution**
```bash
# ❌ This FAILS - agent cannot prompt for approval in background
nohup opencode run -m chutes/MiniMaxAI/MiniMax-M2.1-TEE "Task" > log.txt 2>&1 &
```

## Recommended Strategy

Since true parallel execution with full permissions isn't supported, use **sequential execution** with interactive agents OR have the primary agent coordinate and delegate work using the Task tool.

### Sequential Execution Example
```bash
# Agent 1: Security Audit
opencode run -m chutes/MiniMaxAI/MiniMax-M2.1-TEE "Run security audit on src/auth/ and src/database/encryption.py. Check for: SQL injection, authentication bypasses, timing attacks, weak crypto. Apply .claude/rules security standards."

# Agent 2: Database Migrations (after Agent 1 completes)
opencode run -m chutes/MiniMaxAI/MiniMax-M2.1-TEE "Create and test database migration for adding indexes to user_id foreign keys. Apply migration and verify with pytest tests/integration/test_database.py"

# Agent 3: API Client Tests
opencode run -m nano-gpt/minimax/minimax-m2.1 "Write unit tests for src/audiobookshelf/client.py covering authentication, error handling, and rate limiting. Use pytest-asyncio and aim for 90%+ coverage."

# Agent 4: Documentation Updates (can run parallel with Agent 3 if coordinated)
opencode run -m nano-gpt/minimax/minimax-m2.1 "Update API documentation in docs/api/ based on current FastAPI endpoints in src/api/. Include authentication examples and error responses."
```

## Best Practices

✅ DO:
- Use interactive mode for agents that need to execute commands
- Assign non-overlapping file scopes to avoid conflicts
- Use Task tool in primary agent to spawn subagents (built-in OpenCode feature)
- Include full context in each prompt (agents don't share state)
- Test agent commands manually first before automation

❌ DON'T:
- Don't use background execution (`&` and `nohup`) - permission prompts fail
- Don't assign same files to multiple agents (causes merge conflicts)
- Don't expect agents to auto-approve dangerous operations (rm, git push, etc.)
