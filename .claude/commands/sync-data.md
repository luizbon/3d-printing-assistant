---
description: Push locally-edited real data files to the Bitwarden vault so other machines can pull them
---

Run `scripts/bw-data-sync.sh push` from the repo root (find it with `git rev-parse
--show-toplevel` — this project lives in a subdirectory of the repo):

```sh
bash "$(git rev-parse --show-toplevel)/scripts/bw-data-sync.sh" push
```

If it fails with a session/auth error, tell the user to run `scripts/bw-refresh-session.sh`
themselves (it needs their master password interactively) and retry.

Report which files were pushed or newly created.
