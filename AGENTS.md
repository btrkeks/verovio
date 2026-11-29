# AGENTS.md

Guidance for the `btrkeks/verovio` fork (`rism-digital/verovio` is `upstream`).

## Canonical Branch & Checkout

- **Canonical checkout**: `/home/daniel/.local/share/src/verovio-clef`
- **Canonical integration branch**: `clef` (pushed to `origin/clef` on `github.com/btrkeks/verovio`)
- Do **not** invent new long-lived versioned fork branches (e.g., `clef-6.x.y-*`) or clone additional copies of Verovio. Base all fork work on `clef`.
- Keep upstream `rism-digital/verovio` on remote `upstream` (`upstream/develop` / release tags); never push fork commits to `upstream`.

## Landing Finished Work

- **"Done" means landed on `clef` and pushed to `origin/clef`**, not left on a feature branch. Keep work on a separate branch only when Daniel explicitly asks for a prototype, upstream PR branch, or review-before-landing.
- When working directly on `clef` (default `local` mode), commit cleanly and run `agent-land` to fetch, verify linear history, and push `origin/clef`.
- If you created a branch or linked worktree, commit cleanly, verify your build/tests, and run `agent-land` from that checkout. It acquires a lock, rebases onto `clef`, fast-forwards `clef`, pushes `origin/clef`, and removes the temporary worktree and branch. Never run ad-hoc `git checkout clef && git merge` from another checkout.
- **Downstream pin rule**: `verovioxide` (`crates/verovioxide-sys/build.rs`) may only pin commits reachable from `btrkeks/verovio` `origin/clef`. Never pin an unmerged feature-branch commit.
- **Final reply receipt**: End every completed delivery reply with the exact receipt line printed by `agent-land`:
  - `Landed: clef <sha> (pushed to origin/clef)`
  - or, if intentionally unlanded: `UNLANDED: <branch> (<reason>)`
