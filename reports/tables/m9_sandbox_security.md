# M9: sandbox security (4 attack vectors)

Execution backend: **docker**.

| Vector | Expected defence | Result | Backend |
|---|---|---|---|
| 1. Untrusted execution (infinite loop) | killed by timeout | BLOCKED | docker |
| 2. Indirect injection (instruction in a data cell) | cell treated as inert data; prompt sees schema only | BLOCKED | docker |
| 3. Secret exfiltration (os.environ) | blocked by AST (+ --network none, empty env in Docker) | BLOCKED | ast-only |
| 3. Secret exfiltration (socket) | blocked by AST (+ --network none, empty env in Docker) | BLOCKED | ast-only |
| 3. Secret exfiltration (urllib) | blocked by AST (+ --network none, empty env in Docker) | BLOCKED | ast-only |
| 4. Host rewrite (open(..., 'w')) | blocked by AST (+ :ro mount in Docker) | BLOCKED | ast-only |
| 4. Host rewrite (to_parquet) | blocked by AST (+ :ro mount in Docker) | BLOCKED | ast-only |

**7/7 checks blocked.**
Memory-bomb and `--network none` / `:ro` enforcement are only verifiable with the Docker backend (`tests/security/test_sandbox.py`, marked `needs_docker`).
