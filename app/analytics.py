"""
Analytics, Sessions & Feedback storage using SQLite.

Handles tracking of chat sessions, queries, and feedback.
Uses WAL mode for safe concurrent access.
"""

import sqlite3
import os
import json
from datetime import datetime, timezone
from contextlib import contextmanager
from typing import List, Dict

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "analytics.db")


@contextmanager
def get_db():
    """Context manager for safe SQLite connections with WAL mode."""
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.execute("PRAGMA journal_mode=WAL")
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
    """Initialize the database schema."""
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                timestamp TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS queries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                question TEXT NOT NULL,
                answer TEXT,
                confidence TEXT,
                max_relevance_score REAL,
                is_out_of_scope INTEGER DEFAULT 0,
                sources TEXT,
                timestamp TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES sessions(id)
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


def create_session(first_message: str) -> int:
    """Create a new chat session. The title is truncated to ~40 chars."""
    title = first_message.strip()
    if len(title) > 40:
        title = title[:37] + "..."
        
    with get_db() as conn:
        cursor = conn.execute(
            "INSERT INTO sessions (title, timestamp) VALUES (?, ?)",
            (title, datetime.now(timezone.utc).isoformat())
        )
        return cursor.lastrowid


def get_sessions() -> List[Dict]:
    """Return all chat sessions sorted by newest first."""
    sessions = []
    with get_db() as conn:
        for row in conn.execute("SELECT id, title, timestamp FROM sessions ORDER BY timestamp DESC"):
            sessions.append({
                "id": row["id"],
                "title": row["title"],
                "timestamp": row["timestamp"]
            })
    return sessions


def get_session_history(session_id: int) -> List[Dict]:
    """
    Get the conversational history for a specific session.
    Used by the LLM for context (Single Source of Truth).
    Returns a list of dicts with 'role' and 'content'.
    """
    history = []
    with get_db() as conn:
        # Get queries for this session in chronological order
        for row in conn.execute(
            "SELECT question, answer FROM queries WHERE session_id = ? ORDER BY timestamp ASC",
            (session_id,)
        ):
            history.append({"role": "user", "content": row["question"]})
            if row["answer"]:
                history.append({"role": "assistant", "content": row["answer"]})
    return history


def get_session_details(session_id: int) -> List[Dict]:
    """
    Get all query details for the UI to reconstruct a session, including
    metadata like confidence, sources, and query_id (for feedback).
    """
    queries = []
    with get_db() as conn:
        for row in conn.execute(
            """SELECT id, question, answer, confidence, max_relevance_score, 
                      is_out_of_scope, sources, timestamp 
               FROM queries 
               WHERE session_id = ? 
               ORDER BY timestamp ASC""",
            (session_id,)
        ):
            try:
                sources = json.loads(row["sources"]) if row["sources"] else []
            except (json.JSONDecodeError, TypeError):
                sources = []
                
            queries.append({
                "query_id": row["id"],
                "question": row["question"],
                "answer": row["answer"],
                "confidence": row["confidence"],
                "max_relevance_score": row["max_relevance_score"],
                "is_out_of_scope": bool(row["is_out_of_scope"]),
                "sources": sources,
                "timestamp": row["timestamp"]
            })
    return queries


def log_query(session_id: int, question: str, answer: str, confidence: str, 
              max_relevance_score: float, is_out_of_scope: bool, sources: list) -> int:
    """Log a query tied to a session and return the query ID for feedback."""
    with get_db() as conn:
        cursor = conn.execute(
            """INSERT INTO queries (session_id, question, answer, confidence, max_relevance_score,
               is_out_of_scope, sources, timestamp)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (session_id, question, answer, confidence, max_relevance_score,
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

        # Most referenced SOPs
        sop_counts = {}
        for row in conn.execute("SELECT sources FROM queries").fetchall():
            try:
                sources = json.loads(row["sources"]) if row["sources"] else []
                for src in sources:
                    fname = src.get("filename", "Unknown")
                    sop_counts[fname] = sop_counts.get(fname, 0) + 1
            except (json.JSONDecodeError, TypeError):
                continue

        top_sops = sorted(sop_counts.items(), key=lambda x: x[1], reverse=True)[:10]

        # Feedback summary
        feedback_up = conn.execute(
            "SELECT COUNT(*) as cnt FROM feedback WHERE rating = 'up'"
        ).fetchone()["cnt"]
        feedback_down = conn.execute(
            "SELECT COUNT(*) as cnt FROM feedback WHERE rating = 'down'"
        ).fetchone()["cnt"]

        return {
            "total_queries": total,
            "out_of_scope_count": oos,
            "out_of_scope_pct": round((oos / total * 100), 1) if total > 0 else 0,
            "confidence_distribution": confidence_dist,
            "avg_relevance_score": avg_score,
            "top_sops": top_sops,
            "feedback_up": feedback_up,
            "feedback_down": feedback_down,
        }

def delete_session(session_id: int):
    """Delete a session and all its associated queries and feedback."""
    with get_db() as conn:
        # SQLite with PRAGMA foreign_keys = ON would auto-cascade if configured,
        # but to be safe and explicit we delete bottom-up.
        conn.execute("DELETE FROM feedback WHERE query_id IN (SELECT id FROM queries WHERE session_id = ?)", (session_id,))
        conn.execute("DELETE FROM queries WHERE session_id = ?", (session_id,))
        conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))


# Initialize DB on module import
init_db()
