import json
import sqlite3
from abc import ABC, abstractmethod
from contextlib import closing, contextmanager
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from src.models import Analysis, Quality, ROOT


class AnalysisRepository(ABC):
    @abstractmethod
    def save(self, analysis: Analysis) -> int: ...

    @abstractmethod
    def list_runs(self) -> list[dict]: ...

    @abstractmethod
    def load(self, run_id: int) -> Analysis: ...

    @abstractmethod
    def delete(self, run_id: int) -> None: ...


class SQLiteAnalysisRepository(AnalysisRepository):
    def __init__(self, path=ROOT / "database/analytics.db"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS rule_versions(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    settings TEXT UNIQUE NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS analyses(
                    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, period TEXT,
                    model_version TEXT, total_customers INTEGER,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS customer_results(
                    analysis_id INTEGER REFERENCES analyses ON DELETE CASCADE,
                    customer_id TEXT, cluster INTEGER, persona TEXT, features_json TEXT,
                    PRIMARY KEY(analysis_id, customer_id)
                );
                CREATE INDEX IF NOT EXISTS customer_lookup ON customer_results(customer_id);
                CREATE TABLE IF NOT EXISTS cluster_stats(
                    analysis_id INTEGER REFERENCES analyses ON DELETE CASCADE,
                    cluster INTEGER, customer_count INTEGER, percentage REAL,
                    metrics_json TEXT, PRIMARY KEY(analysis_id, cluster)
                );
                CREATE TABLE IF NOT EXISTS data_quality(
                    analysis_id INTEGER PRIMARY KEY REFERENCES analyses ON DELETE CASCADE,
                    missing_count INTEGER, duplicate_count INTEGER, report_json TEXT
                );
            """)

    def rule_versions(self):
        with self.connection() as db:
            return {row["id"]: json.loads(row["settings"])
                    for row in db.execute("SELECT * FROM rule_versions ORDER BY id DESC")}

    def save_rules(self, thresholds):
        settings = json.dumps(thresholds, sort_keys=True, allow_nan=False)
        with self.connection() as db:
            db.execute("INSERT OR IGNORE INTO rule_versions(settings) VALUES (?)", (settings,))
            return db.execute("SELECT id FROM rule_versions WHERE settings=?", (settings,)).fetchone()[0]

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db

    def save(self, analysis):
        rows = analysis.rows
        features = rows.drop(columns=["CUST_ID", "Cluster", "Persona"])
        records = features.to_json(orient="records", lines=True, double_precision=15).splitlines()
        with self.connection() as db:
            run_id = db.execute(
                """INSERT INTO analyses(name, period, model_version, total_customers)
                   VALUES (?, ?, ?, ?)""",
                (analysis.name, analysis.period, analysis.version, len(rows))
            ).lastrowid
            db.executemany("INSERT INTO customer_results VALUES (?,?,?,?,?)", (
                (run_id, customer, int(cluster), persona, data)
                for customer, cluster, persona, data in
                zip(rows.CUST_ID, rows.Cluster, rows.Persona, records, strict=True)
            ))
            for group in analysis.summary().to_dict("records"):
                db.execute("INSERT INTO cluster_stats VALUES (?,?,?,?,?)", (
                    run_id, group.pop("Cluster"), group.pop("Count"), group.pop("Percent"),
                    pd.Series(group).to_json()
                ))
            quality = analysis.quality
            db.execute("INSERT INTO data_quality VALUES (?,?,?,?)", (
                run_id, quality.missing, quality.duplicates, json.dumps(asdict(quality))
            ))
            return run_id

    def list_runs(self):
        with self.connection() as db:
            return [dict(row) for row in db.execute("SELECT * FROM analyses ORDER BY period DESC,id DESC")]

    def load(self, run_id):
        with self.connection() as db:
            row = db.execute("""SELECT a.*, q.report_json FROM analyses a
                JOIN data_quality q ON a.id=q.analysis_id WHERE a.id=?""", (run_id,)).fetchone()
            if row is None:
                raise LookupError("Lần phân tích đã bị xóa.")
            data = db.execute("SELECT * FROM customer_results WHERE analysis_id=? ORDER BY rowid", (run_id,))
            frame = pd.DataFrame([self.decode(item) for item in data])
            for column in frame.columns.difference(["CUST_ID", "Persona"]):
                frame[column] = pd.to_numeric(frame[column])
            return Analysis(row["name"], row["period"], row["model_version"], frame,
                            Quality(**json.loads(row["report_json"])))

    @staticmethod
    def decode(row):
        return {"CUST_ID": row["customer_id"], **json.loads(row["features_json"]),
                "Cluster": row["cluster"], "Persona": row["persona"]}

    def trend(self, version):
        with self.connection() as db:
            return pd.read_sql_query("""SELECT a.period, a.id, s.cluster, s.percentage
                FROM analyses a JOIN cluster_stats s ON a.id=s.analysis_id
                WHERE a.model_version=? ORDER BY a.period,a.id,s.cluster""", db, params=(version,))

    def customer(self, code):
        with self.connection() as db:
            records = db.execute("""SELECT a.period, a.id, a.model_version, r.*, s.metrics_json
                FROM customer_results r JOIN analyses a ON a.id=r.analysis_id
                JOIN cluster_stats s ON s.analysis_id=a.id AND s.cluster=r.cluster
                WHERE r.customer_id=? ORDER BY a.period,a.id""", (code,))
            return pd.DataFrame([dict(self.decode(row), period=row["period"], run=row["id"],
                                      version=row["model_version"], means=json.loads(row["metrics_json"]))
                                 for row in records])

    def delete(self, run_id):
        with self.connection() as db:
            db.execute("DELETE FROM analyses WHERE id=?", (run_id,))
