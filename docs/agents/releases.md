# Releases (read when releasing or versioning)

- Version format `<game version>-r<N>` per component (`walkthrough/version.toml`,
  `mods/mclg/mod.toml`); tags `walkthrough/v0.77.5-r1`, `mclg/v0.77.5-r1`. A broken
  release is fixed by bumping N. `pyproject.toml`'s version follows the walkthrough's game
  version (PEP 440 cannot hold per-component revisions).
- A component whose release would be identical to its last one (same files apart from the
  revision number; `release/fingerprint.py`, stored in the tag) is not released and not bumped;
  `--force` overrides, a new `--game-version` is always released.
- Work happens on a local `dev` branch. `main` gets exactly one commit per release,
  written by `uv run tom-release <components> [--bump | --game-version X]` (a snapshot
  of dev); it first runs `tom-verify` on the tree unless that tree already passed (`--skip-verify` to
  skip), so the push hook does not rerun the slow tests. Push `main` and the new tags together: `git push --atomic origin main <tags>`.
  `publish.yml` then tests, packages every tagged component, and creates their releases
  only if all of them succeeded (never one alone); Pages deploys once the repo is public.
