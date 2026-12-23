# Codex kickoff prompt

Paste the following into Codex after extracting this handover into a private repository and opening the checkout. This is a request for a **future implementation session**, not a record of work already done.

---

You are helping me build a standalone self-hosted News Intelligence Reader for my existing Miniflux installation. Read AGENTS.md, README.md, all six docs/*.md files, and .env.example. Inspect the repository before making changes.

My goal is a private custom reader with a dark editorial UI, readable headline and excerpt, categories, unread/starred views, synchronized reading status, and eventually English/Mandarin audio, continuous playback and persistent translation/audio caching. My Miniflux REST read API tests passed; the sanitized results and known API concerns are in docs/MINIFLUX_API.md. Never use or request the exposed old browser token. I will supply a new dedicated token via secure runtime configuration if we later authorize a live test.

Begin by summarizing confirmed requirements, open decisions and proposed defaults. Propose the smallest Phase 1A implementation, file structure, data contracts, auth approach, test strategy and commands. Ask me to approve the framework/auth and scope before scaffolding. Suggested stack is FastAPI + Vue 3 + TypeScript + Tailwind, but treat it as proposed. Use offline synthetic fixtures and mocked upstream; default loopback binding and read-only behavior. Do not require Azure, translation or the AI Worker for Phase 1. Do not implement later phases prematurely.

Once I approve Phase 1A, implement local read-only reader only, with server-side credentials, strict DTO projection, safe content rendering, pagination and dynamic categories. Include tests for empty/malformed/future-dated results, secrets in upstream data, auth and errors, and a responsive dark UI. Run and report actual test/build results. Do not enable writes until we agree on Phase 1B and verify the installed Miniflux API contract; no real writes without separate approval for a test entry and restoration.

I want the existing Miniflux, PostgreSQL and AI Worker left untouched. No production calls, DNS changes, deploys, SSH, direct database access, paid API calls, commits or pushes unless I explicitly authorize those actions. If the environment has no access to production, mock it and report that limitation, don't work around it. Keep non-sensitive README setup and decisions updated. Stop for review at the end of Phase 1A.

---
