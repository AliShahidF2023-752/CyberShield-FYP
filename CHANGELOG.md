# CHANGELOG.md — CyberShield Native Build

> Append one entry per milestone or significant change. Format: `## [M1] YYYY-MM-DD` then `### Added`, `### Changed`, `### Fixed`.

## [M1] 2026-12-09 — Foundation (in progress)

### Added
- Git repository initialized (branch `main`)
- State files: AGENT.md, progress.md, changes.md, DECISIONS.md, CHANGELOG.md
- README.md with quick start and project structure
- .gitignore (Python, Node, DB, env, IDE, OS, logs, secrets, build artifacts)

### In progress
- Backend skeleton (FastAPI app factory, config, logging, errors, health/ready)
- Native setup scripts (setup.sh, dev.sh, prod/)
- Quality gate script + CI

### TODO (M1 completion)
- `scripts/setup.sh` verified end-to-end on this machine
- `scripts/dev.sh` starts all processes
- Health/ready endpoints tested and curl-verified
- `scripts/check.sh` green on skeleton
- `.github/workflows/ci.yml`