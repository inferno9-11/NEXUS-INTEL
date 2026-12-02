"""Flask REST API & SSE streaming server for the Autonomous AI Relationship Intelligence Agent."""

from __future__ import annotations

import json
import logging
import os
import queue
import uuid
from typing import Optional

from flask import Flask, Response, g, jsonify, request, send_from_directory, stream_with_context
from flask_cors import CORS

from backend.agent.recursive_engine import RecursiveResearchEngine
from backend.config import BASE_DIR, CONFIG
from backend.database import GraphDatabase
from backend.models import CONFIDENCE_LEVELS, RELATIONSHIP_CATEGORIES
from backend.security import SlidingWindowRateLimiter, is_safe_public_url, sanitize_text
from backend.seed.verified_accounts import ensure_demo_accounts, seed_hul_investigation, seed_infosys_investigation

FRONTEND_DIST = BASE_DIR / "frontend" / "dist"

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def create_app(db: GraphDatabase | None = None, seed_demos: bool = True) -> Flask:
    app = Flask(__name__, static_folder=str(FRONTEND_DIST), static_url_path="/")
    allowed_origins = os.environ.get("CORS_ORIGINS", "*")
    CORS(app, origins=allowed_origins, supports_credentials=True)

    graph_db = db or GraphDatabase()
    if seed_demos:
        ensure_demo_accounts(graph_db)
    recovered = graph_db.recover_interrupted_jobs()
    if recovered:
        logger.info("Recovered %d interrupted research job(s) from previous run.", recovered)

    engine = RecursiveResearchEngine(graph_db)
    rate_limiter = SlidingWindowRateLimiter(max_requests=CONFIG.rate_limit_per_minute, window_seconds=60)
    app.config["GRAPH_DB"] = graph_db
    app.config["RESEARCH_ENGINE"] = engine

    def _get_session_id() -> Optional[str]:
        sid = (request.headers.get("X-Session-Id") or request.cookies.get("nexus_session") or "").strip()
        return sid[:64] if sid else None

    def _client_key() -> str:
        forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        ip = forwarded or request.remote_addr or "unknown"
        sid = _get_session_id() or ip
        return f"{ip}:{sid}"

    @app.before_request
    def assign_session():
        sid = _get_session_id()
        if not sid:
            sid = f"sess_{uuid.uuid4().hex[:16]}"
            g.new_session_id = sid
        g.session_id = sid

    @app.after_request
    def add_security_headers(resp: Response) -> Response:
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if request.path.startswith("/api/") and not request.path.endswith("/stream"):
            resp.headers["Cache-Control"] = "no-store"
        if getattr(g, "new_session_id", None):
            resp.set_cookie(
                "nexus_session",
                g.new_session_id,
                httponly=True,
                samesite="Lax",
                secure=request.is_secure,
                max_age=60 * 60 * 24 * 30,
            )
        return resp

    # ------------------------------------------------------------------
    # Config & Health
    # ------------------------------------------------------------------
    @app.get("/api/health")
    def health():
        try:
            active_jobs = graph_db.count_active_jobs()
            db_ok = True
        except Exception as exc:
            logger.error("Health check DB error: %s", exc)
            active_jobs = -1
            db_ok = False
        frontend_ready = (FRONTEND_DIST / "index.html").exists()
        status_code = 200 if db_ok else 503
        return (
            jsonify(
                {
                    "status": "ok" if db_ok else "degraded",
                    "database": "ok" if db_ok else "error",
                    "frontend_bundle": frontend_ready,
                    "active_jobs": active_jobs,
                    "agent": CONFIG.to_safe_dict(),
                }
            ),
            status_code,
        )

    @app.get("/api/config")
    def get_config():
        return jsonify(CONFIG.to_safe_dict())

    @app.post("/api/config")
    def update_config():
        if not CONFIG.allow_runtime_key_edit:
            return jsonify({"error": "Server-side API credentials are managed via environment variables."}), 403
        payload = request.get_json(silent=True) or {}
        CONFIG.update_keys(
            gemini_api_key=payload.get("gemini_api_key"),
            openai_api_key=payload.get("openai_api_key"),
            tavily_api_key=payload.get("tavily_api_key"),
            serper_api_key=payload.get("serper_api_key"),
            llm_model=payload.get("llm_model"),
        )
        return jsonify(CONFIG.to_safe_dict())

    # ------------------------------------------------------------------
    # Investigations CRUD & Agent Control
    # ------------------------------------------------------------------
    @app.get("/api/investigations")
    def list_investigations():
        sid = request.headers.get("X-Session-Id") or request.cookies.get("nexus_session")
        return jsonify(
            {
                "investigations": graph_db.list_investigations(session_id=sid),
                "categories": RELATIONSHIP_CATEGORIES,
                "confidence_levels": CONFIDENCE_LEVELS,
            }
        )

    @app.post("/api/investigations")
    def create_investigation():
        allowed, retry_after = rate_limiter.allow(_client_key())
        if not allowed:
            return (
                jsonify({"error": f"Rate limit exceeded. Please wait {retry_after}s before starting another research job."}),
                429,
            )

        data = request.get_json(silent=True) or {}
        company_name = sanitize_text(data.get("company_name") or "", 120)
        target_name = sanitize_text(data.get("target_input_name") or "", 120)
        target_title = sanitize_text(data.get("target_input_title") or "", 140)
        company_website = sanitize_text(data.get("company_website") or "", 300)
        sales_offering = sanitize_text(data.get("sales_offering") or "", 200)

        if not company_name or not target_name or not target_title:
            return jsonify({"error": "company_name, target_input_name, and target_input_title are required."}), 400

        if company_website:
            if not company_website.startswith(("http://", "https://")):
                company_website = f"https://{company_website}"
            safe, reason = is_safe_public_url(company_website)
            if not safe:
                return jsonify({"error": f"Invalid company website URL: {reason}"}), 400

        depth_mode = data.get("depth_mode", "level_2")
        if depth_mode not in CONFIG.default_depth_budgets:
            depth_mode = "level_2"

        auto_start = bool(data.get("auto_start", True))
        if auto_start and graph_db.count_active_jobs() >= CONFIG.max_concurrent_jobs:
            return (
                jsonify({"error": "Research capacity is currently busy with other live jobs. Please try again shortly."}),
                429,
            )

        sid = getattr(g, "session_id", None) or "public"
        inv = graph_db.create_investigation(
            company_name=company_name,
            company_website=company_website,
            target_input_name=target_name,
            target_input_title=target_title,
            sales_offering=sales_offering,
            depth_mode=depth_mode,
            session_id=sid,
            is_demo=False,
        )
        if auto_start:
            engine.start_autonomous_research(inv["id"])
        return jsonify(inv), 201

    @app.get("/api/investigations/<inv_id>")
    def get_investigation(inv_id: str):
        inv = graph_db.get_investigation(inv_id)
        if not inv:
            return jsonify({"error": "Investigation not found"}), 404
        return jsonify(
            {
                "investigation": inv,
                "nodes": graph_db.get_nodes(inv_id),
                "edges": graph_db.get_edges(inv_id),
                "logs": graph_db.get_logs(inv_id),
                "categories": RELATIONSHIP_CATEGORIES,
                "confidence_levels": CONFIDENCE_LEVELS,
            }
        )

    @app.delete("/api/investigations/<inv_id>")
    def delete_investigation(inv_id: str):
        inv = graph_db.get_investigation(inv_id)
        if not inv:
            return jsonify({"error": "Investigation not found"}), 404
        if inv.get("is_demo"):
            return jsonify({"error": "Verified demonstration accounts cannot be deleted."}), 403
        sid = request.headers.get("X-Session-Id") or request.cookies.get("nexus_session")
        if not graph_db.can_modify_investigation(inv_id, sid):
            return jsonify({"error": "You can only delete investigations created in your session."}), 403
        graph_db.delete_investigation(inv_id)
        return jsonify({"deleted": True, "id": inv_id})

    @app.post("/api/investigations/<inv_id>/pause")
    def pause_investigation(inv_id: str):
        if not graph_db.get_investigation(inv_id):
            return jsonify({"error": "Investigation not found"}), 404
        engine.pause_research(inv_id)
        return jsonify({"status": "paused"})

    @app.post("/api/investigations/<inv_id>/resume")
    def resume_investigation(inv_id: str):
        if not graph_db.get_investigation(inv_id):
            return jsonify({"error": "Investigation not found"}), 404
        engine.resume_research(inv_id)
        return jsonify({"status": "researching"})

    @app.post("/api/investigations/<inv_id>/nodes/<node_id>/expand")
    def expand_node(inv_id: str, node_id: str):
        allowed, retry_after = rate_limiter.allow(_client_key())
        if not allowed:
            return jsonify({"error": f"Rate limit exceeded. Retry in {retry_after}s."}), 429
        if not graph_db.get_investigation(inv_id) or not graph_db.get_node(node_id):
            return jsonify({"error": "Investigation or node not found"}), 404
        if graph_db.count_active_jobs() >= CONFIG.max_concurrent_jobs:
            return jsonify({"error": "Concurrent research limit reached. Please wait a moment."}), 429
        engine.expand_single_node(inv_id, node_id)
        return jsonify({"status": "expanding", "node_id": node_id})

    @app.get("/api/investigations/<inv_id>/nodes/<node_id>")
    def get_person_profile(inv_id: str, node_id: str):
        profile = graph_db.get_person_profile(inv_id, node_id)
        if not profile:
            return jsonify({"error": "Node not found"}), 404
        return jsonify(profile)

    @app.get("/api/investigations/<inv_id>/path")
    def find_path(inv_id: str):
        source = request.args.get("source", "").strip()
        target = request.args.get("target", "").strip()
        confirmed_only = request.args.get("confirmed_only", "0") in ("1", "true", "yes")
        if not source or not target:
            return jsonify({"error": "Both source and target node IDs are required."}), 400
        return jsonify(graph_db.find_shortest_path(inv_id, source, target, confirmed_only=confirmed_only))

    @app.get("/api/investigations/<inv_id>/stream")
    def stream_events(inv_id: str):
        ctrl = engine.get_control(inv_id)
        sub_q = ctrl.subscribe()

        @stream_with_context
        def event_stream():
            try:
                yield f"event: connected\ndata: {json.dumps({'investigation_id': inv_id})}\n\n"
                while True:
                    try:
                        msg = sub_q.get(timeout=12)
                        yield f"event: {msg['event']}\ndata: {json.dumps(msg['data'])}\n\n"
                    except queue.Empty:
                        yield "event: ping\ndata: {}\n\n"
            finally:
                ctrl.unsubscribe(sub_q)

        resp = Response(event_stream(), mimetype="text/event-stream")
        resp.headers["Cache-Control"] = "no-cache, no-transform"
        resp.headers["X-Accel-Buffering"] = "no"
        resp.headers["Connection"] = "keep-alive"
        return resp

    @app.post("/api/demo/reset")
    def reset_demos():
        if not CONFIG.allow_runtime_key_edit:
            return jsonify({"error": "Demo reset is restricted in public production mode."}), 403
        hul = seed_hul_investigation(graph_db, force=True)
        infy = seed_infosys_investigation(graph_db, force=True)
        return jsonify({"restored": [hul["id"], infy["id"]]})

    # ------------------------------------------------------------------
    # Static Frontend Serving (Production Build)
    # ------------------------------------------------------------------
    @app.get("/")
    def serve_index():
        if (FRONTEND_DIST / "index.html").exists():
            return send_from_directory(str(FRONTEND_DIST), "index.html")
        return jsonify(
            {
                "message": "Autonomous AI Relationship Intelligence Agent API is running.",
                "frontend_dev": "Run `npm run dev` in ./frontend or build with `npm run build`.",
            }
        )

    @app.errorhandler(404)
    def fallback_spa(err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Not found"}), 404
        if (FRONTEND_DIST / "index.html").exists():
            return send_from_directory(str(FRONTEND_DIST), "index.html")
        return jsonify({"error": "Not found"}), 404

    return app


if __name__ == "__main__":
    application = create_app()
    port = int(os.environ.get("PORT", "5000"))
    host = os.environ.get("HOST", "0.0.0.0")
    application.run(host=host, port=port, debug=False, threaded=True)
