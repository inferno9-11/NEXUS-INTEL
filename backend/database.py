"""Persistent SQLite Graph Database and NetworkX pathfinding engine."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

import networkx as nx

from backend.config import DATABASE_URL, DB_PATH
from backend.models import CONFIDENCE_LEVELS, EntityNode, RelationshipEdge


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _merge_unique_dicts(existing: list[dict], incoming: list[dict], key_fields: tuple[str, ...]) -> list[dict]:
    merged = list(existing)
    seen = {
        tuple(str(item.get(k, "")).strip().lower() for k in key_fields)
        for item in merged
    }
    for item in incoming:
        key = tuple(str(item.get(k, "")).strip().lower() for k in key_fields)
        if key not in seen and any(key):
            seen.add(key)
            merged.append(item)
    return merged


def _merge_unique_strs(existing: list[str], incoming: list[str]) -> list[str]:
    seen = {s.strip() for s in existing if s and s.strip()}
    out = [s.strip() for s in existing if s and s.strip()]
    for s in incoming:
        if s and s.strip() and s.strip() not in seen:
            seen.add(s.strip())
            out.append(s.strip())
    return out


class GraphDatabase:
    """Thread-safe SQLite/PostgreSQL-backed graph storage for relationship intelligence."""

    def __init__(self, db_path: Optional[Path] = None, database_url: Optional[str] = None) -> None:
        self.database_url = (database_url if database_url is not None else DATABASE_URL).strip()
        self.use_postgres = bool(self.database_url and db_path is None)
        self.db_path = Path(db_path or DB_PATH)
        if not self.use_postgres:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()

    def _sql(self, query: str) -> str:
        return query.replace("?", "%s") if self.use_postgres else query

    def _exec(self, conn: Any, query: str, params: tuple | list = ()) -> Any:
        return conn.execute(self._sql(query), params)

    @contextmanager
    def _connect(self) -> Iterator[Any]:
        if self.use_postgres:
            import psycopg
            from psycopg.rows import dict_row

            conn = psycopg.connect(self.database_url, row_factory=dict_row)
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        else:
            conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA busy_timeout = 5000;")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _init_schema(self) -> None:
        id_serial = "SERIAL PRIMARY KEY" if self.use_postgres else "INTEGER PRIMARY KEY AUTOINCREMENT"
        statements = [
            """
            CREATE TABLE IF NOT EXISTS investigations (
                id TEXT PRIMARY KEY,
                company_name TEXT NOT NULL,
                company_website TEXT DEFAULT '',
                target_input_name TEXT NOT NULL,
                target_input_title TEXT NOT NULL,
                verified_target_name TEXT DEFAULT '',
                verified_target_title TEXT DEFAULT '',
                verification_status TEXT DEFAULT 'pending',
                verification_summary TEXT DEFAULT '',
                sales_offering TEXT DEFAULT '',
                depth_mode TEXT DEFAULT 'level_2',
                status TEXT DEFAULT 'idle',
                target_node_id TEXT DEFAULT '',
                session_id TEXT DEFAULT 'public',
                is_demo INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS nodes (
                id TEXT PRIMARY KEY,
                investigation_id TEXT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                node_type TEXT NOT NULL,
                current_title TEXT DEFAULT '',
                current_company TEXT DEFAULT '',
                location TEXT DEFAULT '',
                summary TEXT DEFAULT '',
                responsibilities_json TEXT DEFAULT '[]',
                career_history_json TEXT DEFAULT '[]',
                education_json TEXT DEFAULT '[]',
                board_memberships_json TEXT DEFAULT '[]',
                contact_channels_json TEXT DEFAULT '[]',
                aliases_json TEXT DEFAULT '[]',
                sales_relevance_score REAL DEFAULT 0.0,
                sales_relevance_reason TEXT DEFAULT '',
                depth INTEGER DEFAULT 0,
                is_target INTEGER DEFAULT 0,
                expanded INTEGER DEFAULT 0,
                verification_status TEXT DEFAULT 'verified',
                conflicts_json TEXT DEFAULT '[]',
                source_urls_json TEXT DEFAULT '[]',
                last_verified_date TEXT DEFAULT '',
                metadata_json TEXT DEFAULT '{}'
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_nodes_inv ON nodes(investigation_id)",
            "CREATE INDEX IF NOT EXISTS idx_nodes_name ON nodes(investigation_id, name)",
            """
            CREATE TABLE IF NOT EXISTS edges (
                id TEXT PRIMARY KEY,
                investigation_id TEXT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
                source_id TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
                target_id TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
                category TEXT NOT NULL,
                description TEXT NOT NULL,
                time_period TEXT DEFAULT '',
                evidence TEXT DEFAULT '',
                source_url TEXT DEFAULT '',
                source_type TEXT DEFAULT 'reputable_news',
                confidence_level TEXT DEFAULT 'confirmed',
                is_confirmed INTEGER DEFAULT 1,
                overlap_verified INTEGER DEFAULT 0,
                last_verified_date TEXT DEFAULT '',
                weight REAL DEFAULT 1.0
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_edges_inv ON edges(investigation_id)",
            "CREATE INDEX IF NOT EXISTS idx_edges_endpoints ON edges(investigation_id, source_id, target_id)",
            f"""
            CREATE TABLE IF NOT EXISTS agent_logs (
                id {id_serial},
                investigation_id TEXT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
                timestamp TEXT NOT NULL,
                stage TEXT NOT NULL,
                message TEXT NOT NULL,
                detail_json TEXT DEFAULT '{{}}'
            )
            """,
        ]
        with self._lock, self._connect() as conn:
            for stmt in statements:
                conn.execute(stmt)
            # Safe migrations for existing SQLite databases
            if not self.use_postgres:
                cols = {r["name"] for r in conn.execute("PRAGMA table_info(investigations)").fetchall()}
                if "session_id" not in cols:
                    conn.execute("ALTER TABLE investigations ADD COLUMN session_id TEXT DEFAULT 'public'")
                if "is_demo" not in cols:
                    conn.execute("ALTER TABLE investigations ADD COLUMN is_demo INTEGER DEFAULT 0")

    # ------------------------------------------------------------------
    # Investigations
    # ------------------------------------------------------------------
    def create_investigation(
        self,
        company_name: str,
        target_input_name: str,
        target_input_title: str,
        company_website: str = "",
        sales_offering: str = "",
        depth_mode: str = "level_2",
        inv_id: Optional[str] = None,
        session_id: str = "public",
        is_demo: bool = False,
    ) -> dict[str, Any]:
        inv_id = inv_id or f"inv_{uuid.uuid4().hex[:10]}"
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            self._exec(
                conn,
                """
                INSERT INTO investigations (
                    id, company_name, company_website, target_input_name,
                    target_input_title, sales_offering, depth_mode,
                    status, session_id, is_demo, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'queued', ?, ?, ?, ?)
                """,
                (
                    inv_id,
                    company_name.strip(),
                    company_website.strip(),
                    target_input_name.strip(),
                    target_input_title.strip(),
                    sales_offering.strip(),
                    depth_mode,
                    session_id or "public",
                    int(is_demo),
                    now,
                    now,
                ),
            )
        return self.get_investigation(inv_id)  # type: ignore[return-value]

    def update_investigation(self, inv_id: str, **fields: Any) -> Optional[dict[str, Any]]:
        allowed = {
            "company_name",
            "company_website",
            "target_input_name",
            "target_input_title",
            "verified_target_name",
            "verified_target_title",
            "verification_status",
            "verification_summary",
            "sales_offering",
            "depth_mode",
            "status",
            "target_node_id",
            "is_demo",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return self.get_investigation(inv_id)
        updates["updated_at"] = utc_now_iso()
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        params = list(updates.values()) + [inv_id]
        with self._lock, self._connect() as conn:
            self._exec(conn, f"UPDATE investigations SET {set_clause} WHERE id = ?", params)
        return self.get_investigation(inv_id)

    def get_investigation(self, inv_id: str) -> Optional[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = self._exec(conn, "SELECT * FROM investigations WHERE id = ?", (inv_id,)).fetchone()
            if not row:
                return None
            item = dict(row)
            item["is_demo"] = bool(item.get("is_demo", 0))
            counts = self._exec(
                conn,
                """
                SELECT
                    (SELECT COUNT(*) FROM nodes WHERE investigation_id = ?) AS node_count,
                    (SELECT COUNT(*) FROM nodes WHERE investigation_id = ? AND node_type = 'person') AS person_count,
                    (SELECT COUNT(*) FROM edges WHERE investigation_id = ?) AS edge_count,
                    (SELECT COUNT(*) FROM edges WHERE investigation_id = ? AND is_confirmed = 1) AS confirmed_edge_count
                """,
                (inv_id, inv_id, inv_id, inv_id),
            ).fetchone()
            item["stats"] = dict(counts) if counts else {}
            return item

    def list_investigations(self, session_id: Optional[str] = None) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if session_id:
                rows = self._exec(
                    conn,
                    "SELECT id FROM investigations WHERE is_demo = 1 OR session_id = ? ORDER BY is_demo DESC, updated_at DESC",
                    (session_id,),
                ).fetchall()
            else:
                rows = self._exec(
                    conn,
                    "SELECT id FROM investigations ORDER BY is_demo DESC, updated_at DESC",
                ).fetchall()
            return [inv for r in rows if (inv := self.get_investigation(r["id"]))]

    def can_access_investigation(self, inv_id: str, session_id: Optional[str]) -> bool:
        inv = self.get_investigation(inv_id)
        if not inv:
            return False
        if inv.get("is_demo") or not session_id:
            return True
        return inv.get("session_id") in (session_id, "public", "", None)

    def can_modify_investigation(self, inv_id: str, session_id: Optional[str], allow_demo_mutation: bool = False) -> bool:
        inv = self.get_investigation(inv_id)
        if not inv:
            return False
        if inv.get("is_demo") and not allow_demo_mutation:
            return False
        if not session_id:
            return True
        return inv.get("session_id") == session_id

    def count_active_jobs(self) -> int:
        with self._lock, self._connect() as conn:
            row = self._exec(
                conn,
                "SELECT COUNT(*) AS cnt FROM investigations WHERE status IN ('verifying', 'researching')",
            ).fetchone()
            return int(row["cnt"]) if row else 0

    def recover_interrupted_jobs(self) -> int:
        """Mark any jobs left in verifying/researching from a prior restart as interrupted."""
        with self._lock, self._connect() as conn:
            rows = self._exec(
                conn,
                "SELECT id FROM investigations WHERE status IN ('verifying', 'researching')",
            ).fetchall()
            count = 0
            for r in rows:
                inv_id = r["id"]
                self._exec(
                    conn,
                    "UPDATE investigations SET status = 'interrupted', updated_at = ? WHERE id = ?",
                    (utc_now_iso(), inv_id),
                )
                count += 1
        for r in rows:
            self.add_log(
                r["id"],
                "control",
                "Server restarted while research was running. Preserved all discovered entities; click Resume to continue.",
            )
        return count

    def delete_investigation(self, inv_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = self._exec(conn, "DELETE FROM investigations WHERE id = ?", (inv_id,))
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Nodes & Edges
    # ------------------------------------------------------------------
    def _row_to_node(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "investigation_id": row["investigation_id"],
            "name": row["name"],
            "node_type": row["node_type"],
            "current_title": row["current_title"],
            "current_company": row["current_company"],
            "location": row["location"],
            "summary": row["summary"],
            "responsibilities": json.loads(row["responsibilities_json"] or "[]"),
            "career_history": json.loads(row["career_history_json"] or "[]"),
            "education": json.loads(row["education_json"] or "[]"),
            "board_memberships": json.loads(row["board_memberships_json"] or "[]"),
            "contact_channels": json.loads(row["contact_channels_json"] or "[]"),
            "aliases": json.loads(row["aliases_json"] or "[]"),
            "sales_relevance_score": row["sales_relevance_score"],
            "sales_relevance_reason": row["sales_relevance_reason"],
            "depth": row["depth"],
            "is_target": bool(row["is_target"]),
            "expanded": bool(row["expanded"]),
            "verification_status": row["verification_status"],
            "conflicts": json.loads(row["conflicts_json"] or "[]"),
            "source_urls": json.loads(row["source_urls_json"] or "[]"),
            "last_verified_date": row["last_verified_date"],
            "metadata": json.loads(row["metadata_json"] or "{}"),
        }

    def _row_to_edge(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "investigation_id": row["investigation_id"],
            "source_id": row["source_id"],
            "target_id": row["target_id"],
            "category": row["category"],
            "description": row["description"],
            "time_period": row["time_period"],
            "evidence": row["evidence"],
            "source_url": row["source_url"],
            "source_type": row["source_type"],
            "confidence_level": row["confidence_level"],
            "is_confirmed": bool(row["is_confirmed"]),
            "overlap_verified": bool(row["overlap_verified"]),
            "last_verified_date": row["last_verified_date"],
            "weight": row["weight"],
        }

    def get_node(self, node_id: str) -> Optional[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = self._exec(conn, "SELECT * FROM nodes WHERE id = ?", (node_id,)).fetchone()
            return self._row_to_node(row) if row else None

    def get_nodes(self, inv_id: str) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = self._exec(
                conn,
                "SELECT * FROM nodes WHERE investigation_id = ? ORDER BY is_target DESC, depth ASC, sales_relevance_score DESC",
                (inv_id,),
            ).fetchall()
            return [self._row_to_node(r) for r in rows]

    def get_edges(self, inv_id: str) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = self._exec(
                conn,
                "SELECT * FROM edges WHERE investigation_id = ?",
                (inv_id,),
            ).fetchall()
            return [self._row_to_edge(r) for r in rows]

    def upsert_node(self, node: EntityNode) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            existing = self._exec(conn, "SELECT * FROM nodes WHERE id = ?", (node.id,)).fetchone()
            verified_date = node.last_verified_date or today_iso()
            if not existing:
                self._exec(
                    conn,
                    """
                    INSERT INTO nodes (
                        id, investigation_id, name, node_type, current_title, current_company,
                        location, summary, responsibilities_json, career_history_json,
                        education_json, board_memberships_json, contact_channels_json,
                        aliases_json, sales_relevance_score, sales_relevance_reason,
                        depth, is_target, expanded, verification_status,
                        conflicts_json, source_urls_json, last_verified_date, metadata_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        node.id,
                        node.investigation_id,
                        node.name.strip(),
                        node.node_type,
                        node.current_title.strip(),
                        node.current_company.strip(),
                        node.location.strip(),
                        node.summary.strip(),
                        json.dumps(node.responsibilities),
                        json.dumps(node.career_history),
                        json.dumps(node.education),
                        json.dumps(node.board_memberships),
                        json.dumps(node.contact_channels),
                        json.dumps(node.aliases),
                        float(node.sales_relevance_score),
                        node.sales_relevance_reason.strip(),
                        int(node.depth),
                        int(node.is_target),
                        int(node.expanded),
                        node.verification_status,
                        json.dumps(node.conflicts),
                        json.dumps(node.source_urls),
                        verified_date,
                        json.dumps(node.metadata),
                    ),
                )
            else:
                cur = self._row_to_node(existing)
                merged_resp = _merge_unique_strs(cur["responsibilities"], node.responsibilities)
                merged_career = _merge_unique_dicts(cur["career_history"], node.career_history, ("company", "title"))
                merged_edu = _merge_unique_dicts(cur["education"], node.education, ("institution", "degree"))
                merged_boards = _merge_unique_dicts(cur["board_memberships"], node.board_memberships, ("organization", "role"))
                merged_contacts = _merge_unique_dicts(cur["contact_channels"], node.contact_channels, ("channel_type", "value"))
                merged_aliases = _merge_unique_strs(cur["aliases"], node.aliases)
                merged_conflicts = _merge_unique_strs(cur["conflicts"], node.conflicts)
                merged_sources = _merge_unique_strs(cur["source_urls"], node.source_urls)
                merged_meta = {**cur["metadata"], **node.metadata}

                self._exec(
                    conn,
                    """
                    UPDATE nodes SET
                        name = ?,
                        current_title = ?,
                        current_company = ?,
                        location = ?,
                        summary = ?,
                        responsibilities_json = ?,
                        career_history_json = ?,
                        education_json = ?,
                        board_memberships_json = ?,
                        contact_channels_json = ?,
                        aliases_json = ?,
                        sales_relevance_score = ?,
                        sales_relevance_reason = ?,
                        depth = ?,
                        is_target = ?,
                        expanded = ?,
                        verification_status = ?,
                        conflicts_json = ?,
                        source_urls_json = ?,
                        last_verified_date = ?,
                        metadata_json = ?
                    WHERE id = ?
                    """,
                    (
                        node.name.strip() or cur["name"],
                        node.current_title.strip() or cur["current_title"],
                        node.current_company.strip() or cur["current_company"],
                        node.location.strip() or cur["location"],
                        node.summary.strip() if len(node.summary.strip()) >= len(cur["summary"]) else cur["summary"],
                        json.dumps(merged_resp),
                        json.dumps(merged_career),
                        json.dumps(merged_edu),
                        json.dumps(merged_boards),
                        json.dumps(merged_contacts),
                        json.dumps(merged_aliases),
                        max(float(cur["sales_relevance_score"]), float(node.sales_relevance_score)),
                        node.sales_relevance_reason.strip() or cur["sales_relevance_reason"],
                        min(int(cur["depth"]), int(node.depth)),
                        int(cur["is_target"] or node.is_target),
                        int(cur["expanded"] or node.expanded),
                        node.verification_status or cur["verification_status"],
                        json.dumps(merged_conflicts),
                        json.dumps(merged_sources),
                        verified_date,
                        json.dumps(merged_meta),
                        node.id,
                    ),
                )
            self._exec(
                conn,
                "UPDATE investigations SET updated_at = ? WHERE id = ?",
                (utc_now_iso(), node.investigation_id),
            )
        return self.get_node(node.id)  # type: ignore[return-value]

    def mark_node_expanded(self, node_id: str, expanded: bool = True) -> None:
        with self._lock, self._connect() as conn:
            self._exec(conn, "UPDATE nodes SET expanded = ? WHERE id = ?", (int(expanded), node_id))

    def upsert_edge(self, edge: RelationshipEdge) -> dict[str, Any]:
        conf_meta = CONFIDENCE_LEVELS.get(edge.confidence_level, CONFIDENCE_LEVELS["medium"])
        is_confirmed = bool(conf_meta["is_confirmed"]) and edge.is_confirmed
        weight = float(conf_meta["weight"])
        verified_date = edge.last_verified_date or today_iso()

        with self._lock, self._connect() as conn:
            existing = self._exec(
                conn,
                """
                SELECT * FROM edges
                WHERE investigation_id = ?
                  AND category = ?
                  AND ((source_id = ? AND target_id = ?) OR (source_id = ? AND target_id = ?))
                """,
                (
                    edge.investigation_id,
                    edge.category,
                    edge.source_id,
                    edge.target_id,
                    edge.target_id,
                    edge.source_id,
                ),
            ).fetchone()

            if not existing:
                self._exec(
                    conn,
                    """
                    INSERT INTO edges (
                        id, investigation_id, source_id, target_id, category, description,
                        time_period, evidence, source_url, source_type, confidence_level,
                        is_confirmed, overlap_verified, last_verified_date, weight
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        edge.id,
                        edge.investigation_id,
                        edge.source_id,
                        edge.target_id,
                        edge.category,
                        edge.description.strip(),
                        edge.time_period.strip(),
                        edge.evidence.strip(),
                        edge.source_url.strip(),
                        edge.source_type,
                        edge.confidence_level,
                        int(is_confirmed),
                        int(edge.overlap_verified),
                        verified_date,
                        weight,
                    ),
                )
                edge_id = edge.id
            else:
                cur_rank = CONFIDENCE_LEVELS.get(existing["confidence_level"], {"rank": 1})["rank"]
                new_rank = conf_meta["rank"]
                edge_id = existing["id"]
                best_conf = edge.confidence_level if new_rank >= cur_rank else existing["confidence_level"]
                best_confirmed = int(bool(existing["is_confirmed"]) or is_confirmed)
                best_evidence = edge.evidence.strip() if len(edge.evidence.strip()) > len(existing["evidence"]) else existing["evidence"]
                self._exec(
                    conn,
                    """
                    UPDATE edges SET
                        description = ?,
                        time_period = ?,
                        evidence = ?,
                        source_url = ?,
                        confidence_level = ?,
                        is_confirmed = ?,
                        overlap_verified = ?,
                        last_verified_date = ?,
                        weight = ?
                    WHERE id = ?
                    """,
                    (
                        edge.description.strip() or existing["description"],
                        edge.time_period.strip() or existing["time_period"],
                        best_evidence,
                        edge.source_url.strip() or existing["source_url"],
                        best_conf,
                        best_confirmed,
                        int(bool(existing["overlap_verified"]) or edge.overlap_verified),
                        verified_date,
                        max(float(existing["weight"]), weight),
                        edge_id,
                    ),
                )
            row = self._exec(conn, "SELECT * FROM edges WHERE id = ?", (edge_id,)).fetchone()
            return self._row_to_edge(row)

    # ------------------------------------------------------------------
    # Logs
    # ------------------------------------------------------------------
    def add_log(self, inv_id: str, stage: str, message: str, detail: Optional[dict] = None) -> dict[str, Any]:
        ts = utc_now_iso()
        with self._lock, self._connect() as conn:
            if self.use_postgres:
                row = self._exec(
                    conn,
                    "INSERT INTO agent_logs (investigation_id, timestamp, stage, message, detail_json) VALUES (?, ?, ?, ?, ?) RETURNING id",
                    (inv_id, ts, stage, message, json.dumps(detail or {})),
                ).fetchone()
                log_id = row["id"] if row else 0
            else:
                cur = self._exec(
                    conn,
                    "INSERT INTO agent_logs (investigation_id, timestamp, stage, message, detail_json) VALUES (?, ?, ?, ?, ?)",
                    (inv_id, ts, stage, message, json.dumps(detail or {})),
                )
                log_id = cur.lastrowid
            return {
                "id": log_id,
                "investigation_id": inv_id,
                "timestamp": ts,
                "stage": stage,
                "message": message,
                "detail": detail or {},
            }

    def get_logs(self, inv_id: str, limit: int = 200) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = self._exec(
                conn,
                "SELECT * FROM agent_logs WHERE investigation_id = ? ORDER BY id DESC LIMIT ?",
                (inv_id, limit),
            ).fetchall()
            out = []
            for r in reversed(rows):
                out.append(
                    {
                        "id": r["id"],
                        "investigation_id": r["investigation_id"],
                        "timestamp": r["timestamp"],
                        "stage": r["stage"],
                        "message": r["message"],
                        "detail": json.loads(r["detail_json"] or "{}"),
                    }
                )
            return out

    # ------------------------------------------------------------------
    # Graph Analytics & Shortest Path
    # ------------------------------------------------------------------
    def build_nx_graph(self, inv_id: str, confirmed_only: bool = False) -> nx.MultiGraph:
        g = nx.MultiGraph()
        for n in self.get_nodes(inv_id):
            g.add_node(n["id"], **n)
        for e in self.get_edges(inv_id):
            if confirmed_only and not e["is_confirmed"]:
                continue
            # Lower cost for higher-confidence & person-to-person hops
            conf_weight = max(0.25, float(e["weight"] or 0.5))
            cost = round(1.0 / conf_weight, 3)
            g.add_edge(e["source_id"], e["target_id"], key=e["id"], cost=cost, **e)
        return g

    def find_shortest_path(
        self, inv_id: str, source_id: str, target_id: str, confirmed_only: bool = False
    ) -> dict[str, Any]:
        g = self.build_nx_graph(inv_id, confirmed_only=confirmed_only)
        if source_id not in g or target_id not in g:
            return {"found": False, "reason": "One or both nodes not found in graph.", "node_ids": [], "edge_ids": [], "hops": []}
        if source_id == target_id:
            node = self.get_node(source_id)
            return {"found": True, "node_ids": [source_id], "edge_ids": [], "hops": [], "nodes": [node] if node else []}

        # Collapse MultiGraph into simple Graph keeping minimum-cost edge between each pair
        simple = nx.Graph()
        for n, data in g.nodes(data=True):
            simple.add_node(n, **data)
        for u, v, data in g.edges(data=True):
            cost = data.get("cost", 1.0)
            if not simple.has_edge(u, v) or cost < simple[u][v]["cost"]:
                simple.add_edge(u, v, **data)

        try:
            path_nodes = nx.shortest_path(simple, source=source_id, target=target_id, weight="cost")
        except nx.NetworkXNoPath:
            return {"found": False, "reason": "No verified path exists between these entities yet.", "node_ids": [], "edge_ids": [], "hops": []}

        hops = []
        edge_ids = []
        nodes_map = {n["id"]: n for n in self.get_nodes(inv_id)}
        for idx in range(len(path_nodes) - 1):
            u, v = path_nodes[idx], path_nodes[idx + 1]
            edge_data = dict(simple[u][v])
            edge_ids.append(edge_data["id"])
            hops.append(
                {
                    "from": nodes_map.get(u, {"id": u, "name": u}),
                    "to": nodes_map.get(v, {"id": v, "name": v}),
                    "edge": edge_data,
                }
            )
        return {
            "found": True,
            "hop_count": len(hops),
            "node_ids": path_nodes,
            "edge_ids": edge_ids,
            "nodes": [nodes_map[nid] for nid in path_nodes if nid in nodes_map],
            "hops": hops,
        }

    def get_person_profile(self, inv_id: str, node_id: str) -> Optional[dict[str, Any]]:
        node = self.get_node(node_id)
        if not node:
            return None
        inv = self.get_investigation(inv_id)
        nodes_map = {n["id"]: n for n in self.get_nodes(inv_id)}
        edges = self.get_edges(inv_id)

        connected_edges = []
        for e in edges:
            if e["source_id"] == node_id or e["target_id"] == node_id:
                other_id = e["target_id"] if e["source_id"] == node_id else e["source_id"]
                other_node = nodes_map.get(other_id)
                if other_node:
                    connected_edges.append({**e, "connected_node": other_node})

        target_path = None
        if inv and inv.get("target_node_id") and inv["target_node_id"] != node_id:
            target_path = self.find_shortest_path(inv_id, inv["target_node_id"], node_id)

        return {
            "node": node,
            "relationships": connected_edges,
            "path_from_target": target_path,
            "target_node_id": inv.get("target_node_id") if inv else "",
        }
