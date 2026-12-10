---
name: commit-format
description: Use whenever writing a git commit message in the Trailback repo. Every commit subject must be "[<branch> - <feature>] If applied this commit will <change>".
---

# Trailback commit message format

Every commit in this repo uses this subject line:

```
[<branch> - <feature>] If applied this commit will <what the change does>
```

- `<branch>`: the current branch, exactly as `git branch --show-current` prints it.
- `<feature>`: the Spec Kit feature or area the change belongs to: `refund-engine`, `requests-refunds`, `supplier-policies`, or for work outside a feature `docs`, `setup`, `data`.
- `<what the change does>`: lower case, present tense, no full stop, so the sentence reads on from "If applied this commit will". Keep the whole subject under about 100 characters.

Optional body after a blank line: why the change was made, in plain sentences.

End every message with the attribution trailer required by the session (currently `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`), after a blank line.

## Examples

```
[main - setup] If applied this commit will add the design doc, spec 001 and Spec Kit config
```

```
[001-refund-engine - refund-engine] If applied this commit will price items by the first policy row the lead time passes

First engine code. Golden cases WE-1..WE-5 pass.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
```

## Rules

- Commit only when the user asks.
- The `commit-msg` hook in `.githooks/` (enabled with `git config core.hooksPath .githooks`) rejects subjects that don't match. Never bypass it with `--no-verify`.
