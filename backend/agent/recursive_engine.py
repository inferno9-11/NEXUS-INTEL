"""Recursive Research Engine: Autonomous priority-queue graph expansion with pause/resume & SSE events."""

from __future__ import annotations

import concurrent.futures
import heapq
import logging
import queue
import threading
import uuid
from typing import Any, Optional

from backend.agent.contact_finder import ContactDiscoveryEngine
from backend.agent.entity_resolver import EntityResolutionEngine, make_entity_id
from backend.agent.extractor import RelationshipExtractionEngine, score_sales_relevance
from backend.agent.planner import ResearchPlanner
from backend.agent.search_engine import SearchDiscoveryEngine
from backend.agent.verifier import EvidenceVerificationEngine, check_tenure_overlap
from backend.config import CONFIG
from backend.database import GraphDatabase, today_iso
from backend.models import EntityNode, RelationshipEdge

logger = logging.getLogger(__name__)


class InvestigationRunControl:
    """Thread-safe pause/resume/cancel control and SSE subscriber broadcast per investigation."""

    def __init__(self) -> None:
        self.pause_flag = threading.Event()
        self.stop_flag = threading.Event()
        self.subscribers: list[queue.Queue] = []
        self._lock = threading.Lock()
        self.active_thread: Optional[threading.Thread] = None

    def publish(self, event_type: str, payload: dict[str, Any]) -> None:
        msg = {"event": event_type, "data": payload}
        with self._lock:
            for q in list(self.subscribers):
                try:
                    q.put_nowait(msg)
                except queue.Full:
                    pass

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=500)
        with self._lock:
            self.subscribers.append(q)
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._lock:
            if q in self.subscribers:
                self.subscribers.remove(q)


class RecursiveResearchEngine:
    """Coordinates target verification, recursive relationship discovery, and single-node expansion."""

    def __init__(self, db: GraphDatabase) -> None:
        self.db = db
        self.planner = ResearchPlanner()
        self.search = SearchDiscoveryEngine(timeout=CONFIG.request_timeout)
        self.resolver = EntityResolutionEngine()
        self.extractor = RelationshipExtractionEngine()
        self.verifier = EvidenceVerificationEngine()
        self.contacts = ContactDiscoveryEngine()
        self._controls: dict[str, InvestigationRunControl] = {}
        self._ctrl_lock = threading.Lock()

    def get_control(self, inv_id: str) -> InvestigationRunControl:
        with self._ctrl_lock:
            if inv_id not in self._controls:
                self._controls[inv_id] = InvestigationRunControl()
            return self._controls[inv_id]

    def _emit_log(self, inv_id: str, stage: str, message: str, detail: Optional[dict] = None) -> None:
        entry = self.db.add_log(inv_id, stage, message, detail)
        self.get_control(inv_id).publish("log", entry)

    def start_autonomous_research(self, inv_id: str) -> None:
        ctrl = self.get_control(inv_id)
        if ctrl.active_thread and ctrl.active_thread.is_alive():
            ctrl.pause_flag.clear()
            return
        ctrl.pause_flag.clear()
        ctrl.stop_flag.clear()
        t = threading.Thread(target=self._run_full_pipeline, args=(inv_id,), daemon=True)
        ctrl.active_thread = t
        t.start()

    def pause_research(self, inv_id: str) -> None:
        ctrl = self.get_control(inv_id)
        ctrl.pause_flag.set()
        self.db.update_investigation(inv_id, status="paused")
        self._emit_log(inv_id, "control", "Research paused by user. Discovered graph state preserved.")
        ctrl.publish("status", {"status": "paused"})

    def resume_research(self, inv_id: str) -> None:
        ctrl = self.get_control(inv_id)
        ctrl.pause_flag.clear()
        if ctrl.active_thread and ctrl.active_thread.is_alive():
            self.db.update_investigation(inv_id, status="researching")
            self._emit_log(inv_id, "control", "Resuming autonomous research from preserved frontier.")
            ctrl.publish("status", {"status": "researching"})
        else:
            self.start_autonomous_research(inv_id)

    def expand_single_node(self, inv_id: str, node_id: str) -> None:
        """Spawn background expansion specifically for any user-selected node."""
        ctrl = self.get_control(inv_id)
        ctrl.pause_flag.clear()
        ctrl.stop_flag.clear()
        t = threading.Thread(target=self._run_single_node_expansion, args=(inv_id, node_id), daemon=True)
        t.start()

    # ------------------------------------------------------------------
    # Internal Execution Pipelines
    # ------------------------------------------------------------------
    def _run_single_node_expansion(self, inv_id: str, node_id: str) -> None:
        inv = self.db.get_investigation(inv_id)
        node = self.db.get_node(node_id)
        if not inv or not node:
            return
        ctrl = self.get_control(inv_id)
        self.db.update_investigation(inv_id, status="researching")
        ctrl.publish("status", {"status": "researching"})
        try:
            self._emit_log(
                inv_id,
                "expand",
                f"Expanding network from {node['name']} ({node.get('current_title') or node['node_type']})...",
                {"node_id": node_id},
            )
            discovered_ids = self._research_entity(inv, node, is_primary_target=bool(node.get("is_target")))
            self.db.mark_node_expanded(node_id, True)
            self._emit_log(
                inv_id,
                "expand",
                f"Completed expansion of {node['name']}: discovered/updated {len(discovered_ids)} connected entities.",
                {"node_id": node_id, "discovered_count": len(discovered_ids)},
            )
            self.db.update_investigation(inv_id, status="completed")
            ctrl.publish("status", {"status": "completed"})
        except Exception as exc:
            logger.exception("Node expansion failed: %s", exc)
            self._emit_log(inv_id, "error", f"Expansion error for {node['name']}: {exc}")
            self.db.update_investigation(inv_id, status="completed")
            ctrl.publish("status", {"status": "completed"})

    def _run_full_pipeline(self, inv_id: str) -> None:
        inv = self.db.get_investigation(inv_id)
        if not inv:
            return
        ctrl = self.get_control(inv_id)
        self.db.update_investigation(inv_id, status="verifying")
        ctrl.publish("status", {"status": "verifying"})

        try:
            # Stage 1: Verify target person, company, and title before proceeding
            target_node = self._verify_and_seed_target(inv)
            if not target_node or ctrl.stop_flag.is_set():
                return

            inv = self.db.get_investigation(inv_id) or inv
            budget = CONFIG.default_depth_budgets.get(inv["depth_mode"], CONFIG.default_depth_budgets["level_2"])
            max_depth = int(budget["max_depth"])
            max_nodes = int(budget["max_nodes"])
            min_relevance = float(budget["min_relevance"])

            self.db.update_investigation(inv_id, status="researching")
            ctrl.publish("status", {"status": "researching"})
            self._emit_log(
                inv_id,
                "planner",
                f"Starting recursive relationship discovery (mode={inv['depth_mode']}, max_depth={max_depth}, max_nodes={max_nodes}).",
            )

            # Priority queue: (-relevance_score, depth, node_id)
            frontier: list[tuple[float, int, str]] = []
            visited_expanded: set[str] = set()

            # Seed frontier with any unexpanded person nodes (starting with target)
            for n in self.db.get_nodes(inv_id):
                if n["expanded"]:
                    visited_expanded.add(n["id"])
                elif n["node_type"] == "person" and n["depth"] < max_depth:
                    heapq.heappush(frontier, (-float(n.get("sales_relevance_score", 0.5)), n["depth"], n["id"]))

            if target_node["id"] not in visited_expanded:
                heapq.heappush(frontier, (-1.0, 0, target_node["id"]))

            while frontier and not ctrl.stop_flag.is_set():
                # Check pause
                while ctrl.pause_flag.is_set() and not ctrl.stop_flag.is_set():
                    threading.Event().wait(0.4)

                current_nodes = self.db.get_nodes(inv_id)
                if len(current_nodes) >= max_nodes:
                    self._emit_log(inv_id, "budget", f"Reached research node budget ({max_nodes} entities). Stopping expansion.")
                    break

                neg_score, depth, node_id = heapq.heappop(frontier)
                if node_id in visited_expanded or depth >= max_depth:
                    continue
                node = self.db.get_node(node_id)
                if not node or node["node_type"] != "person":
                    continue
                if not node["is_target"] and (-neg_score) < min_relevance and depth >= 1:
                    self._emit_log(
                        inv_id,
                        "filter",
                        f"Skipping {node['name']} (relevance {-neg_score:.2f} below threshold {min_relevance:.2f}).",
                    )
                    continue

                visited_expanded.add(node_id)
                new_ids = self._research_entity(inv, node, is_primary_target=bool(node.get("is_target")))
                self.db.mark_node_expanded(node_id, True)

                for child_id in new_ids:
                    child = self.db.get_node(child_id)
                    if (
                        child
                        and child["node_type"] == "person"
                        and child_id not in visited_expanded
                        and child["depth"] < max_depth
                    ):
                        heapq.heappush(
                            frontier,
                            (-float(child.get("sales_relevance_score", 0.5)), child["depth"], child_id),
                        )

            final_status = "paused" if ctrl.pause_flag.is_set() else "completed"
            self.db.update_investigation(inv_id, status=final_status)
            ctrl.publish("status", {"status": final_status})
            final_stats = (self.db.get_investigation(inv_id) or {}).get("stats", {})
            self._emit_log(
                inv_id,
                "complete",
                f"Autonomous research finished ({final_stats.get('node_count', 0)} entities, {final_stats.get('edge_count', 0)} relationships).",
                final_stats,
            )
        except Exception as exc:
            logger.exception("Investigation pipeline error: %s", exc)
            self._emit_log(inv_id, "error", f"Research pipeline error: {exc}")
            self.db.update_investigation(inv_id, status="completed")
            ctrl.publish("status", {"status": "completed"})

    def _verify_and_seed_target(self, inv: dict[str, Any]) -> Optional[dict[str, Any]]:
        inv_id = inv["id"]
        ctrl = self.get_control(inv_id)

        # If target node already exists (e.g., resumed), return it
        if inv.get("target_node_id"):
            existing = self.db.get_node(inv["target_node_id"])
            if existing:
                return existing

        self._emit_log(
            inv_id,
            "verify",
            f"Verifying target executive '{inv['target_input_name']}' ({inv['target_input_title']}) at {inv['company_name']}...",
        )
        plan = self.planner.build_target_verification_plan(
            company_name=inv["company_name"],
            target_name=inv["target_input_name"],
            target_title=inv["target_input_title"],
            company_website=inv.get("company_website", ""),
            sales_offering=inv.get("sales_offering", ""),
            depth_mode=inv.get("depth_mode", "level_2"),
        )

        search_results: list[dict[str, Any]] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            futs = [pool.submit(self.search.search_web, q, 5) for q in plan.verification_queries[:3]]
            try:
                for fut in concurrent.futures.as_completed(futs, timeout=CONFIG.request_timeout + 3.0):
                    try:
                        search_results.extend(fut.result())
                    except Exception:
                        pass
            except concurrent.futures.TimeoutError:
                pass

        fetched_pages: list[dict[str, Any]] = []
        if inv.get("company_website"):
            fetched_pages.extend(self.search.crawl_company_leadership_pages(inv["company_website"])[:3])
        extra_urls = [
            r["url"]
            for r in search_results
            if r.get("url") and not any(p["url"] == r["url"] for p in fetched_pages)
        ]
        fetched_pages.extend(self.search.fetch_pages_parallel(extra_urls, max_pages=3, max_chars=9000))

        ver = self.extractor.verify_target_executive(
            company_name=inv["company_name"],
            target_input_name=inv["target_input_name"],
            target_input_title=inv["target_input_title"],
            search_results=search_results,
            fetched_pages=fetched_pages,
        )

        verified_name = ver.get("verified_name") or inv["target_input_name"]
        verified_title = ver.get("verified_title") or inv["target_input_title"]
        source_url = ver.get("source_url") or (fetched_pages[0]["url"] if fetched_pages else "")

        target_id = make_entity_id(inv_id, "person", verified_name)
        company_id = make_entity_id(inv_id, "company", inv["company_name"])

        contact_channels = self.contacts.extract_from_texts(
            person_name=verified_name,
            company_name=inv["company_name"],
            company_website=inv.get("company_website", ""),
            fetched_pages=fetched_pages,
            search_results=search_results,
        )

        rel_score, rel_reason = score_sales_relevance(verified_title, ver.get("summary", ""), inv.get("sales_offering", ""), depth=0)

        target_node = EntityNode(
            id=target_id,
            investigation_id=inv_id,
            name=verified_name,
            node_type="person",
            current_title=verified_title,
            current_company=inv["company_name"],
            summary=ver.get("summary", ""),
            career_history=[
                {
                    "company": inv["company_name"],
                    "title": verified_title,
                    "is_current": True,
                    "verified": bool(ver.get("verified")),
                    "source_url": source_url,
                }
            ],
            contact_channels=contact_channels,
            sales_relevance_score=rel_score,
            sales_relevance_reason=rel_reason,
            depth=0,
            is_target=True,
            verification_status=ver.get("status", "verified"),
            conflicts=ver.get("conflicts", []),
            source_urls=[source_url] if source_url else [],
            last_verified_date=today_iso(),
        )
        saved_target = self.db.upsert_node(target_node)

        company_node = EntityNode(
            id=company_id,
            investigation_id=inv_id,
            name=inv["company_name"],
            node_type="company",
            current_title="Primary Target Account",
            current_company=inv["company_name"],
            summary=f"Target enterprise account ({inv.get('company_website') or inv['company_name']}).",
            sales_relevance_score=0.95,
            depth=1,
            source_urls=[inv["company_website"]] if inv.get("company_website") else [],
            last_verified_date=today_iso(),
        )
        saved_company = self.db.upsert_node(company_node)

        conf_lvl, is_conf, src_type = self.verifier.score_confidence(
            source_url=source_url,
            evidence_text=ver.get("evidence", ver.get("summary", "")),
            company_website=inv.get("company_website", ""),
            category="current_company",
        )
        edge = RelationshipEdge(
            id=f"edge_{uuid.uuid4().hex[:10]}",
            investigation_id=inv_id,
            source_id=target_id,
            target_id=company_id,
            category="current_company",
            description=f"Serves as {verified_title} of {inv['company_name']}",
            time_period="Current",
            evidence=ver.get("evidence", ver.get("summary", "")),
            source_url=source_url,
            source_type=src_type,
            confidence_level=conf_lvl,
            is_confirmed=is_conf,
            last_verified_date=today_iso(),
        )
        saved_edge = self.db.upsert_edge(edge)

        self.db.update_investigation(
            inv_id,
            verified_target_name=verified_name,
            verified_target_title=verified_title,
            verification_status=ver.get("status", "verified"),
            verification_summary=ver.get("summary", ""),
            target_node_id=target_id,
        )

        self._emit_log(
            inv_id,
            "verify",
            f"Verified target: {verified_name} — {verified_title} at {inv['company_name']} ({ver.get('status')}).",
            {"verified_name": verified_name, "source_url": source_url},
        )
        ctrl.publish("graph_update", {"nodes": [saved_target, saved_company], "edges": [saved_edge]})
        return saved_target

    def _research_entity(
        self, inv: dict[str, Any], subject: dict[str, Any], is_primary_target: bool = False
    ) -> list[str]:
        """Run multi-category deep discovery on a single person node and persist verified connections."""
        inv_id = inv["id"]
        ctrl = self.get_control(inv_id)
        company_ctx = subject.get("current_company") or inv["company_name"]
        tasks = self.planner.build_person_research_tasks(
            person_name=subject["name"],
            company_name=company_ctx,
            title=subject.get("current_title", ""),
            sales_offering=inv.get("sales_offering", ""),
            is_primary_target=is_primary_target,
        )

        # Limit queries per hop for responsiveness while covering key categories
        query_limit = 4 if is_primary_target else 3
        selected_tasks = tasks[:query_limit]
        for task in selected_tasks:
            self._emit_log(inv_id, "search", f"[{subject['name']}] Searching ({task.category}): {task.query}")

        search_results: list[dict[str, Any]] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            futs = [pool.submit(self.search.search_web, task.query, 5) for task in selected_tasks]
            try:
                for fut in concurrent.futures.as_completed(futs, timeout=CONFIG.request_timeout + 3.0):
                    try:
                        search_results.extend(fut.result())
                    except Exception:
                        pass
            except concurrent.futures.TimeoutError:
                pass

        fetched_pages: list[dict[str, Any]] = []
        if is_primary_target and inv.get("company_website"):
            fetched_pages.extend(self.search.crawl_company_leadership_pages(inv["company_website"])[:3])

        # Prioritize official, wikipedia, and reputable news URLs to fetch
        ranked_urls = sorted(
            search_results,
            key=lambda r: (
                "wikipedia.org" in r.get("url", ""),
                inv["company_name"].split()[0].lower() in r.get("url", "").lower(),
                "linkedin.com" not in r.get("url", ""),
            ),
            reverse=True,
        )
        candidate_urls = [
            res["url"]
            for res in ranked_urls
            if res.get("url") and not any(p["url"] == res["url"] for p in fetched_pages)
        ]
        remaining_slots = max(0, (6 if is_primary_target else 3) - len(fetched_pages))
        if remaining_slots > 0:
            fetched_pages.extend(
                self.search.fetch_pages_parallel(candidate_urls, max_pages=remaining_slots, max_chars=9500)
            )

        extracted = self.extractor.extract_relationships_for_person(
            subject_name=subject["name"],
            subject_company=company_ctx,
            subject_title=subject.get("current_title", ""),
            sales_offering=inv.get("sales_offering", ""),
            search_results=search_results,
            fetched_pages=fetched_pages,
        )

        # Update subject profile & contacts
        prof = extracted.get("subject_profile", {})
        discovered_contacts = self.contacts.extract_from_texts(
            person_name=subject["name"],
            company_name=company_ctx,
            company_website=inv.get("company_website", ""),
            fetched_pages=fetched_pages,
            search_results=search_results,
        )
        updated_subject = self.db.upsert_node(
            EntityNode(
                id=subject["id"],
                investigation_id=inv_id,
                name=subject["name"],
                node_type=subject["node_type"],
                current_title=subject.get("current_title", ""),
                current_company=company_ctx,
                location=prof.get("location", ""),
                summary=prof.get("summary", ""),
                responsibilities=prof.get("responsibilities", []),
                career_history=prof.get("career_history", []),
                education=prof.get("education", []),
                board_memberships=prof.get("board_memberships", []),
                contact_channels=discovered_contacts,
                depth=subject["depth"],
                is_target=bool(subject.get("is_target")),
                expanded=True,
                source_urls=[p["url"] for p in fetched_pages if p.get("url")],
                last_verified_date=today_iso(),
            )
        )

        existing_nodes = self.db.get_nodes(inv_id)
        created_or_updated_ids: list[str] = []
        new_nodes_payload: list[dict[str, Any]] = [updated_subject]
        new_edges_payload: list[dict[str, Any]] = []

        for conn in extracted.get("discovered_connections", []):
            t_name = (conn.get("target_name") or "").strip()
            if not t_name or t_name.lower() == subject["name"].lower():
                continue
            t_type = conn.get("target_type", "person")
            if t_type not in ("person", "company", "board", "institution", "investor"):
                t_type = "person"
            t_company = conn.get("current_company", "") or (company_ctx if conn.get("category") in ("current_company", "board") and t_type == "person" else "")
            t_title = conn.get("current_title", "")
            t_career = conn.get("career_history", [])
            child_depth = subject["depth"] + 1

            rel_score, rel_reason = score_sales_relevance(
                t_title,
                conn.get("description", ""),
                inv.get("sales_offering", ""),
                depth=child_depth,
            )

            # Entity resolution + conflict check
            matched = self.resolver.resolve_existing_node(
                existing_nodes, t_name, t_type, current_company=t_company, career_history=t_career
            )
            conflicts: list[str] = []
            if matched and t_title:
                conflict = self.verifier.detect_title_conflicts(
                    matched.get("current_title", ""), t_title, conn.get("source_url", "")
                )
                if conflict:
                    conflicts.append(conflict)

            candidate_node = self.resolver.build_or_resolve_node(
                existing_nodes=existing_nodes,
                inv_id=inv_id,
                name=t_name,
                node_type=t_type,
                current_title=t_title,
                current_company=t_company,
                career_history=t_career,
                summary=conn.get("description", ""),
                sales_relevance_score=rel_score,
                sales_relevance_reason=rel_reason,
                depth=child_depth,
                conflicts=conflicts,
                source_urls=[conn["source_url"]] if conn.get("source_url") else [],
                last_verified_date=today_iso(),
            )
            saved_child = self.db.upsert_node(candidate_node)
            existing_nodes = [n for n in existing_nodes if n["id"] != saved_child["id"]] + [saved_child]
            created_or_updated_ids.append(saved_child["id"])
            new_nodes_payload.append(saved_child)

            # Check overlapping tenure for former colleague edges
            category = conn.get("category", "current_company")
            overlap_ok = False
            time_period = conn.get("time_period", "")
            if category == "career_former" and t_type == "person":
                shared_comp = t_company or company_ctx
                overlap_ok, overlap_span = check_tenure_overlap(
                    updated_subject.get("career_history", []),
                    saved_child.get("career_history", []),
                    shared_comp,
                )
                if overlap_ok and not time_period:
                    time_period = overlap_span

            conf_lvl, is_conf, src_type = self.verifier.score_confidence(
                source_url=conn.get("source_url", ""),
                evidence_text=conn.get("evidence", conn.get("description", "")),
                company_website=inv.get("company_website", ""),
                overlap_verified=overlap_ok,
                category=category,
                explicitly_inferred=bool(conn.get("explicitly_inferred", False)),
            )

            saved_edge = self.db.upsert_edge(
                RelationshipEdge(
                    id=f"edge_{uuid.uuid4().hex[:10]}",
                    investigation_id=inv_id,
                    source_id=subject["id"],
                    target_id=saved_child["id"],
                    category=category,
                    description=conn.get("description", ""),
                    time_period=time_period,
                    evidence=conn.get("evidence", ""),
                    source_url=conn.get("source_url", ""),
                    source_type=src_type,
                    confidence_level=conf_lvl,
                    is_confirmed=is_conf,
                    overlap_verified=overlap_ok,
                    last_verified_date=today_iso(),
                )
            )
            new_edges_payload.append(saved_edge)

        ctrl.publish("graph_update", {"nodes": new_nodes_payload, "edges": new_edges_payload})
        return created_or_updated_ids
