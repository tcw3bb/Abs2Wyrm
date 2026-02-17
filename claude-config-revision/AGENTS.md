# Global CLAUDE.md

Code must prioritize: security, clarity, consistency, maintainability.

**Language**: English only

---

## Critical Security Rules

- NEVER commit secrets (.env, API keys, passwords)
- ALWAYS use environment variables for credentials
- Test code before committing
- Verify no secrets in staged files before push

---

## Project Standards

### Git
- **Default remote**: `ssh://git@192.168.0.163:555/twebb/<repo>.git`
- **Commit messages**: Conventional commits format
- **.env files**: MUST be in `.gitignore`

### Documentation
- **TROUBLESHOOT.md**: Document every fix (Symptom, Root Cause, Solution, Status)
- **MASTER_TODO.md**: Track all tasks, never delete completed items
- **Project CLAUDE.md**: Must include overview, tech stack, build/test commands

### Security
- Escape all user inputs (prevent injection)
- Escape all outputs (prevent code execution)
- Follow rules in `.claude/rules/` for each language
- Use `/security-*` skills for language-specific audits

---

## Quality Requirements

- All tests pass before commit
- No hardcoded credentials
- Pre-commit hooks enforced (Husky for Node.js, pre-commit for Python)

---

## AI Collaboration

When writing guides for other AI agents:
- Assign different files to prevent conflicts
- Write prompts that work for any AI model
- Include testing verification steps
- Keep code simple, secure, well-documented

---

## New Projects

Use: `~/.claude/templates/new-project.sh <project-name>`

See `~/.claude/templates/` for templates and detailed setup instructions.
