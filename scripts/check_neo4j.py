"""Prove Neo4j + GDS work, then merge the result into reports/metrics/m0_data_verification.json."""
import json, os, sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.config import load_env, load_global


def check() -> dict:
    pw = os.getenv("NEO4J_PASSWORD")
    if not pw:
        return {"status": "error: NEO4J_PASSWORD not set (cp .env.example .env and edit it)"}
    uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    user = os.getenv("NEO4J_USER", "neo4j")
    try:
        from neo4j import GraphDatabase
        with GraphDatabase.driver(uri, auth=(user, pw)) as driver:
            driver.verify_connectivity()
            with driver.session() as s:
                res = {"status": "ok", "ping": s.run("RETURN 1 AS x").single()["x"]}
                res["server"] = s.run(
                    "CALL dbms.components() YIELD name, versions, edition "
                    "RETURN name, versions, edition").data()
                try:
                    res["gds_version"] = s.run("RETURN gds.version() AS v").single()["v"]
                    res["gds_procedure_count"] = s.run(
                        "CALL gds.list() YIELD name RETURN count(name) AS n").single()["n"]
                except Exception as e:
                    res["status"] = "connected but GDS not callable"
                    res["gds_error"] = f"{type(e).__name__}: {e}"
                return res
    except Exception as e:
        return {"status": f"unreachable: {type(e).__name__}: {e}"}


if __name__ == "__main__":
    load_env()
    cfg = load_global()
    result = check()
    result["checked_at"] = datetime.now(timezone.utc).isoformat()
    dest = ROOT / cfg.paths["reports"] / "metrics" / "m0_data_verification.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(dest.read_text()) if dest.exists() else {}
    data["neo4j"] = result
    dest.write_text(json.dumps(data, indent=2, default=str))
    print(json.dumps(result, indent=2, default=str))
    sys.exit(0 if result.get("status") == "ok" else 1)
