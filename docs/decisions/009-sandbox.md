# ADR 009: Docker Code-as-Action sandbox (analytics only)

**Status:** accepted (M9). **Concepts:** [Session 3 / 5: Code-as-Action], [Session 3-5: sandboxing, 4 attack vectors], [Session 4: least privilege].

## Decision
An LLM may write pandas analytics inside `<execute_python>...</execute_python>`. It runs on a read-only, time-filtered extract (<= 10,000 rows, no secrets). Code-as-Action is **analytics only**: it can never emit a `Decision` or choose an action.

## Defence in depth
1. **AST policy** (`policy.py`): allow-list `pandas, numpy, math, statistics`; rejects `os, subprocess, socket, urllib, requests, shutil, pathlib`, `open`, `eval`, `exec`, `__import__`, dunder attributes, `read_*` / `to_*` I/O. Stricter than the spec: all `open()` calls are rejected, not only write mode.
2. **Container flags**: `--network none --read-only --tmpfs /tmp:size=64m --memory 512m --cpus 1.0 --pids-limit 64 --user 1000:1000 --rm`, no env vars.
3. **Read-only mount**: extract mounted `:ro`.
4. **Harness**: restricted builtins and import hook inside the container; timeout 10 s (container killed), stdout capped at 8,192 bytes.
5. **Prompt**: only the schema (column names, dtypes) reaches the LLM, never cell values.

| Vector | Blocked by |
|---|---|
| Untrusted execution (loop, memory bomb) | timeout, cgroup memory/pids limits |
| Indirect injection in a data cell | schema-only prompt, data treated as inert |
| Secret exfiltration | AST, `--network none`, empty env |
| Host rewrite | AST, `:ro` mount, `--read-only` |

## Fallback mode
If Docker or the image is unavailable, a restricted local subprocess runs the same harness (empty env, timeout, RLIMIT on Linux). Results are tagged `backend="fallback"`. **It is not a security boundary.** The Docker-only checks (memory bomb) are skipped, not faked.
