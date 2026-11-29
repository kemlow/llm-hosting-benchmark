# Contributing

This is a solo research project, but it follows a normal team workflow so that every change can be traced.

## Workflow

1. Open an issue that says what will be done and when it counts as done.
2. Create a branch from `main` named `<type>/<issue-number>-<short-description>`,
   for example `feat/7-quote-fidelity`.
3. Open a pull request that says `Closes #<issue-number>`.
4. Wait for CI to pass, read the full diff, then squash and merge.

`main` is protected: no direct pushes and no force pushes. Every change goes through a pull request.

## Commit messages

Commits follow [Conventional Commits](https://www.conventionalcommits.org/): `<type>(<scope>): <summary>`.

Types: `feat`, `fix`, `test`, `docs`, `refactor`, `perf`, `ci`, `chore`, plus two for this project:

- `data`: add or change a dataset
- `exp`: add experiment results, configs or logs

Pull request titles use the same format, because they become the commit message on `main`.

## Checks

Run `pre-commit install` once after cloning.
CI runs `ruff check`, `ruff format --check` and `pytest`.
Tests use a mock server only; CI never calls a real model.
GitHub Actions are pinned to full commit SHAs and kept up to date by Dependabot.

## Reproducibility

Every experiment run saves the raw model outputs and a `.meta.json` file
(commit, machine, backend and model version, settings).
Every price and licence has a source link and the date it was checked.

## Decisions

Major decisions are recorded as short Architecture Decision Records (ADRs) in `docs/adr/`.

## Data and secrets

Synthetic data only. Never commit real messages, API keys or model weights.
Secrets go in `.env`, which git ignores. `.env.example` lists the variable names.
