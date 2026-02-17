# Project Templates Usage Guide

Templates for quickly starting new projects with proper structure and security.

---

## Quick Start

### Automated (Recommended)

```bash
~/.claude/templates/new-project.sh my-new-project
```

This will:
1. Copy the project template
2. Initialize git repository
3. Add secure coding rules submodule
4. Create initial commit
5. Set up remote (if provided)

---

### Manual Setup

```bash
# IMPORTANT: Must initialize git BEFORE adding submodule
cp -r ~/.claude/templates/project-template my-new-project
cd my-new-project

# Initialize git
git init

# Add secure coding rules
git submodule add https://github.com/TikiTribe/claude-secure-coding-rules.git .claude/rules

# Initial commit
git add .
git commit -m "Initial commit from template"

# Add remote
git remote add origin ssh://git@192.168.0.163:555/twebb/my-new-project.git
```

---

## Post-Setup Checklist

After creating from template:

1. **Customize CLAUDE.md** with project-specific info
2. **Update README.md** with project description
3. **Configure .env.example** with required variables
4. **Review .gitignore** for language-specific needs
5. **Test build commands** to verify setup

---

## Available Templates

- **`project-template/`** - Generic multi-language template
- **`nextjs-template/`** - Next.js with TypeScript
- **`python-template/`** - Python with FastAPI
- **`docker-template/`** - Containerized application

---

## Template Structure

```
project-template/
├── src/              # Source code
├── tests/            # Test files
├── docs/             # Documentation
├── .claude/
│   ├── commands/     # Custom slash commands
│   ├── rules/        # Secure coding rules (git submodule)
│   └── settings.json # Hook configuration
├── scripts/          # Build/deploy scripts
├── .env.example      # Environment template
├── .gitignore        # Git exclusions
├── .dockerignore     # Docker exclusions
├── CLAUDE.md         # Project documentation
├── README.md         # Project overview
└── TROUBLESHOOT.md   # Known issues and fixes
```

---

## Secure Coding Rules Submodule

All templates include the secure coding rules as a git submodule:

```bash
git submodule add https://github.com/TikiTribe/claude-secure-coding-rules.git .claude/rules
```

**Skills available** (lazy-loaded by language):
- `/security-python` - Python secure coding standards
- `/security-typescript` - TypeScript/Next.js standards
- `/security-javascript` - JavaScript standards
- `/security-general` - Language-agnostic security audit

**Usage**: Skills auto-activate when editing files in that language, or invoke manually for security reviews.

---

## Framework-Specific Templates

### Next.js Template
- App Router structure (`src/app/`)
- TypeScript configuration
- Strict mode enabled
- Analytics in layout.tsx
- Tailwind CSS setup

### Python Template
- `pyproject.toml` for dependencies
- `src/` layout for clean imports
- `requirements.txt` + `requirements-dev.txt`
- `.python-version` file
- pytest configuration

### Docker Template
- Multi-stage builds
- Non-root user configuration
- Health checks
- `.dockerignore` mirrors `.gitignore`
- Development and production configs
