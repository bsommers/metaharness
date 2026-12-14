# 07 — Troubleshooting & FAQ

[← Back to Project README](../../README.md) · [Manual index](README.md)

Extended recipes: [../how-to.md](../how-to.md#debug-common-problems).

## FAQ

**Does metaharness call OpenAI?**  
No. Endpoints are local OpenAI-*compatible* servers. `OPENAI_API_KEY=local` satisfies langchain only.

**Where do files go?**  
`$SANDBOX_ROOT/<thread>/` (default `~/.metaharness/sandbox/<thread>/`).

**Can I use `/var/lib/metaharness/sandbox`?**  
Yes — set `SANDBOX_ROOT` in `.env`. Defaults avoid that so clones need no root.

**Why is Mode A separate?**  
Lead wants GPU 1; if another process (e.g. ollama) holds that card, stop it first.

**Are there secrets in the repo?**  
`.env` is gitignored. Tracked files use placeholders only (`OPENAI_API_KEY=local`). Audit with:

```bash
rg -nE '(/home/[A-Za-z0-9_.-]+|/Users/[A-Za-z0-9_.-]+)' \
  --glob '!.git/**' --glob '!.venv/**' --glob '!data/**' .
```
