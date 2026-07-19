"""
Analytics & Feedback storage using SQLite.

This module provides a lightweight but concurrent-safe analytics system for
tracking user queries, system performance, and answer feedback. SQLite is
chosen over flat JSON files because it handles concurrent writes safely via
its built-in locking — important even for demos to avoid silent data corruption.

Known limitation: SQLite write throughput is bounded by disk fsync. This is
acceptable for a single-user demo but would need a migration to PostgreSQL
or similar for production multi-user workloads.
"""

import sqlite3
import os
import json
from datetime import datetime, timezone
from contextlib import contextmanager

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "analytics.db")


@contextmanager
def get_db():
    """Context manager for safe SQLite connections with WAL mode for better
    concurrent read performance."""
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.execute("PRAGMA journal_mode=WAL")  # Write-Ahead Logging for concurrency
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """Initialize the database schema. Safe to call multiple times (IF NOT EXISTS)."""
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS queries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                answer TEXT,
                confidence TEXT,
                max_relevance_score REAL,
                is_out_of_scope INTEGER DEFAULT 0,
                sources TEXT,
                timestamp TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                query_id INTEGER,
                question TEXT NOT NULL,
                answer TEXT,
                rating TEXT NOT NULL CHECK(rating IN ('up', 'down')),
                comment TEXT,
                timestamp TEXT NOT NULL,
                FOREIGN KEY (query_id) REFERENCES queries(id)
            )
        """)


def log_query(question: str, answer: str, confidence: str, max_relevance_score: float,
              is_out_of_scope: bool, sources: list) -> int:
    """Log a query and return the query ID for feedback linking."""
    with get_db() as conn:
        cursor = conn.execute(
            """INSERT INTO queries (question, answer, confidence, max_relevance_score,
               is_out_of_scope, sources, timestamp)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (question, answer, confidence, max_relevance_score,
             1 if is_out_of_scope else 0, json.dumps(sources),
             datetime.now(timezone.utc).isoformat())
        )
        return cursor.lastrowid


def log_feedback(question: str, answer: str, rating: str, comment: str = "",
                 query_id: int = None):
    """Log user feedback (thumbs up/down) for an answer."""
    with get_db() as conn:
        conn.execute(
            """INSERT INTO feedback (query_id, question, answer, rating, comment, timestamp)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (query_id, question, answer, rating, comment,
             datetime.now(timezone.utc).isoformat())
        )


def get_analytics_summary() -> dict:
    """Return aggregate analytics for the dashboard."""
    with get_db() as conn:
        # Total queries
        total = conn.execute("SELECT COUNT(*) as cnt FROM queries").fetchone()["cnt"]

        # Out-of-scope count
        oos = conn.execute(
            "SELECT COUNT(*) as cnt FROM queries WHERE is_out_of_scope = 1"
        ).fetchone()["cnt"]

        # Confidence distribution
        confidence_dist = {}
        for row in conn.execute(
            "SELECT confidence, COUNT(*) as cnt FROM queries GROUP BY confidence"
        ).fetchall():
            confidence_dist[row["confidence"]] = row["cnt"]

        # Average relevance score
        avg_score_row = conn.execute(
            "SELECT AVG(max_relevance_score) as avg_score FROM queries"
        ).fetchone()
        avg_score = round(avg_score_row["avg_score"], 3) if avg_score_row["avg_score"] else 0

        # Most referenced SOPs (parse sources JSON)
        sop_counts = {}
        for row in conn.execute("SELECT sources FROM queries").fetchall():
            try:
                sources = json.loads(row["sources"]) if row["sources"] else []
                for src in sources:
                    fname = src.get("filename", "Unknown")
                    sop_counts[fname] = sop_counts.get(fname, 0) + 1
            except (json.JSONDecodeError, TypeError):
                continue

        # Sort SOPs by count descending
        top_sops = sorted(sop_counts.items(), key=lambda x: x[1], reverse=True)[:10]

        # Feedback summary
        feedback_up = conn.execute(
            "SELECT COUNT(*) as cnt FROM feedback WHERE rating = 'up'"
        ).fetchone()["cnt"]
        feedback_down = conn.execute(
            "SELECT COUNT(*) as cnt FROM feedback WHERE rating = 'down'"
        ).fetchone()["cnt"]

        # Recent queries (last 10)
        recent = []
        for row in conn.execute(
            "SELECT question, confidence, is_out_of_scope, timestamp FROM queries ORDER BY id DESC LIMIT 10"
        ).fetchall():
            recent.append({
                "question": row["question"],
                "confidence": row["confidence"],
                "is_out_of_scope": bool(row["is_out_of_scope"]),
                "timestamp": row["timestamp"]
            })

        return {
            "total_queries": total,
            "out_of_scope_count": oos,
            "out_of_scope_pct": round((oos / total * 100), 1) if total > 0 else 0,
            "confidence_distribution": confidence_dist,
            "avg_relevance_score": avg_score,
            "top_sops": top_sops,
            "feedback_up": feedback_up,
            "feedback_down": feedback_down,
            "recent_queries": recent
        }


# Initialize DB on module import
init_db()
