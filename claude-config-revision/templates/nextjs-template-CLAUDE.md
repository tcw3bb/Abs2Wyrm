# Next.js Project Template - CLAUDE.md

Project-specific configuration for Next.js applications.

---

## Framework Requirements

### Next.js Structure
- **App Router**: Use `src/app/` directory structure (not pages/)
- **TypeScript**: Strict mode enabled in `tsconfig.json`
- **React**: Strict mode enabled in root layout
- **Analytics**: Implement in `src/app/layout.tsx`

### Directory Structure
```
src/
├── app/              # Next.js App Router
│   ├── layout.tsx    # Root layout with providers
│   ├── page.tsx      # Homepage
│   └── api/          # API routes
├── components/       # React components
├── lib/             # Utility functions
├── hooks/           # Custom React hooks
└── types/           # TypeScript type definitions
```

---

## Build Commands

```bash
# Development
npm run dev

# Production build
npm run build

# Start production server
npm run start

# Linting
npm run lint

# Type checking
npm run type-check
```

---

## Quality Gates

### Before Commit
- TypeScript compiles with no errors: `npm run type-check`
- ESLint passes with no warnings: `npm run lint`
- All tests pass: `npm test`
- Build succeeds: `npm run build`

### Code Standards
- Components: Max 200 lines (split into smaller components)
- Functions: Max 50 lines
- Use Server Components by default, Client Components only when needed
- All components must have TypeScript types

---

## Required Dependencies

```json
{
  "dependencies": {
    "next": "^14.0.0",
    "react": "^18.2.0",
    "react-dom": "^18.2.0"
  },
  "devDependencies": {
    "@types/node": "^20",
    "@types/react": "^18",
    "@types/react-dom": "^18",
    "typescript": "^5",
    "eslint": "^8",
    "eslint-config-next": "^14"
  }
}
```

---

## Environment Variables

```bash
# .env.example
NEXT_PUBLIC_API_URL=http://localhost:3000
DATABASE_URL=postgresql://user:pass@localhost:5432/db
API_SECRET_KEY=your-secret-key-here
```

**IMPORTANT**:
- Client-side vars MUST start with `NEXT_PUBLIC_`
- Never commit `.env.local` or `.env`
- Use `NEXT_PUBLIC_` sparingly (exposed to browser)

---

## Security Requirements

- Sanitize all user inputs
- Use parameterized queries for databases
- Validate environment variables at startup
- Enable Content Security Policy headers
- Use HTTPS in production
- Implement rate limiting on API routes

---

## Testing

```bash
# Unit tests
npm test

# E2E tests
npm run test:e2e

# Coverage
npm run test:coverage
```

Minimum 80% code coverage required.

---

## Deployment

```bash
# Vercel (recommended)
vercel deploy

# Docker
docker build -t app .
docker run -p 3000:3000 app
```

See `.docker/` for multi-stage build configuration.
