"""Repository abstractions and storage backends for analysis runs."""

from __future__ import annotations

import json
import sqlite3
from abc import ABC, abstractmethod
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from src.models import ROOT, Analysis, Quality, RepositoryError, RunNotFoundError


class AnalysisRepository(ABC):
    """Abstract contract for persisting and querying segmentation runs and rule versions."""

    @abstractmethod
    def save(self, analysis: Analysis) -> int: ...

    @abstractmethod
    def list_runs(self) -> list[dict[str, Any]]: ...

    @abstractmethod
    def load(self, run_id: int) -> Analysis: ...

    @abstractmethod
    def delete(self, run_id: int) -> None: ...

    @abstractmethod
    def rule_versions(self) -> dict[int, dict[str, int]]: ...

    @abstractmethod
    def save_rules(self, thresholds: dict[str, int]) -> int: ...

    @abstractmethod
    def trend(self, version: str) -> pd.DataFrame: ...

    @abstractmethod
    def customer(self, code: str) -> pd.DataFrame: ...


class SQLiteAnalysisRepository(AnalysisRepository):
    """SQLite-backed repository with foreign-key cascading and transactional writes."""

    def __init__(self, path: str | Path = ROOT / "database/analytics.db") -> None:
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

    def rule_versions(self) -> dict[int, dict[str, int]]:
        with self.connection() as db:
            return {
                int(row["id"]): json.loads(row["settings"])
                for row in db.execute("SELECT * FROM rule_versions ORDER BY id DESC")
            }

    def save_rules(self, thresholds: dict[str, int]) -> int:
        settings = json.dumps(thresholds, sort_keys=True, allow_nan=False)
        with self.connection() as db:
            db.execute("INSERT OR IGNORE INTO rule_versions(settings) VALUES (?)", (settings,))
            row = db.execute("SELECT id FROM rule_versions WHERE settings=?", (settings,)).fetchone()
            return int(row[0])

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db

    def save(self, analysis: Analysis) -> int:
        rows = analysis.rows
        features = rows.drop(columns=["CUST_ID", "Cluster", "Persona"])
        records = features.to_json(orient="records", lines=True, double_precision=15).splitlines()
        with self.connection() as db:
            cursor = db.execute(
                """INSERT INTO analyses(name, period, model_version, total_customers)
                   VALUES (?, ?, ?, ?)""",
                (analysis.name, analysis.period, analysis.version, len(rows)),
            )
            assert cursor.lastrowid is not None
            run_id = int(cursor.lastrowid)
            db.executemany(
                "INSERT INTO customer_results VALUES (?,?,?,?,?)",
                (
                    (run_id, customer, int(cluster), persona, data)
                    for customer, cluster, persona, data in zip(
                        rows.CUST_ID, rows.Cluster, rows.Persona, records, strict=True
                    )
                ),
            )
            for group in analysis.summary().to_dict("records"):
                db.execute(
                    "INSERT INTO cluster_stats VALUES (?,?,?,?,?)",
                    (
                        run_id,
                        group.pop("Cluster"),
                        group.pop("Count"),
                        group.pop("Percent"),
                        pd.Series(group).to_json(),
                    ),
                )
            quality = analysis.quality
            db.execute(
                "INSERT INTO data_quality VALUES (?,?,?,?)",
                (run_id, quality.missing, quality.duplicates, json.dumps(asdict(quality))),
            )
            return run_id

    def list_runs(self) -> list[dict[str, Any]]:
        with self.connection() as db:
            return [dict(row) for row in db.execute("SELECT * FROM analyses ORDER BY period DESC,id DESC")]

    def load(self, run_id: int) -> Analysis:
        with self.connection() as db:
            row = db.execute(
                """SELECT a.*, q.report_json FROM analyses a
                   JOIN data_quality q ON a.id=q.analysis_id WHERE a.id=?""",
                (run_id,),
            ).fetchone()
            if row is None:
                raise RunNotFoundError("Lần phân tích đã bị xóa.")
            data = db.execute("SELECT * FROM customer_results WHERE analysis_id=? ORDER BY rowid", (run_id,))
            frame = pd.DataFrame([self.decode(item) for item in data])
            for column in frame.columns.difference(["CUST_ID", "Persona"]):
                frame[column] = pd.to_numeric(frame[column])
            return Analysis(
                row["name"],
                row["period"],
                row["model_version"],
                frame,
                Quality(**json.loads(row["report_json"])),
            )

    @staticmethod
    def decode(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "CUST_ID": row["customer_id"],
            **json.loads(row["features_json"]),
            "Cluster": row["cluster"],
            "Persona": row["persona"],
        }

    def trend(self, version: str) -> pd.DataFrame:
        with self.connection() as db:
            return pd.read_sql_query(
                """SELECT a.period, a.id, s.cluster, s.percentage
                   FROM analyses a JOIN cluster_stats s ON a.id=s.analysis_id
                   WHERE a.model_version=? ORDER BY a.period,a.id,s.cluster""",
                db,
                params=(version,),
            )

    def customer(self, code: str) -> pd.DataFrame:
        with self.connection() as db:
            records = db.execute(
                """SELECT a.period, a.id, a.model_version, r.*, s.metrics_json
                   FROM customer_results r JOIN analyses a ON a.id=r.analysis_id
                   JOIN cluster_stats s ON s.analysis_id=a.id AND s.cluster=r.cluster
                   WHERE r.customer_id=? ORDER BY a.period,a.id""",
                (code,),
            )
            return pd.DataFrame(
                [
                    dict(
                        self.decode(row),
                        period=row["period"],
                        run=row["id"],
                        version=row["model_version"],
                        means=json.loads(row["metrics_json"]),
                    )
                    for row in records
                ]
            )

    def delete(self, run_id: int) -> None:
        with self.connection() as db:
            db.execute("DELETE FROM analyses WHERE id=?", (run_id,))


class InMemoryAnalysisRepository(AnalysisRepository):
    """In-memory repository implementing the full AnalysisRepository contract for fast testing."""

    def __init__(self) -> None:
        self._next_run_id = 1
        self._next_rule_id = 1
        self._runs: dict[int, tuple[Analysis, str]] = {}
        self._rules: dict[int, dict[str, int]] = {}
        self._rule_index: dict[str, int] = {}

    def save(self, analysis: Analysis) -> int:
        if analysis.rows["CUST_ID"].duplicated().any():
            raise RepositoryError("Trùng mã khách hàng trong cùng lần phân tích.")
        run_id = self._next_run_id
        self._next_run_id += 1
        snapshot = Analysis(
            name=analysis.name,
            period=analysis.period,
            version=analysis.version,
            rows=analysis.rows.copy(deep=True),
            quality=Quality(
                missing=analysis.quality.missing,
                duplicates=analysis.quality.duplicates,
                warnings=list(analysis.quality.warnings),
                source=analysis.quality.source,
            ),
            n_clusters=analysis.n_clusters,
        )
        timestamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")
        self._runs[run_id] = (snapshot, timestamp)
        return run_id

    def list_runs(self) -> list[dict[str, Any]]:
        items = [
            {
                "id": run_id,
                "name": analysis.name,
                "period": analysis.period,
                "model_version": analysis.version,
                "total_customers": len(analysis.rows),
                "created_at": created_at,
            }
            for run_id, (analysis, created_at) in self._runs.items()
        ]
        return sorted(items, key=lambda item: (item["period"], item["id"]), reverse=True)

    def load(self, run_id: int) -> Analysis:
        if run_id not in self._runs:
            raise RunNotFoundError("Lần phân tích đã bị xóa.")
        analysis, _ = self._runs[run_id]
        return Analysis(
            name=analysis.name,
            period=analysis.period,
            version=analysis.version,
            rows=analysis.rows.copy(deep=True),
            quality=Quality(
                missing=analysis.quality.missing,
                duplicates=analysis.quality.duplicates,
                warnings=list(analysis.quality.warnings),
                source=analysis.quality.source,
            ),
            n_clusters=analysis.n_clusters,
        )

    def delete(self, run_id: int) -> None:
        self._runs.pop(run_id, None)

    def rule_versions(self) -> dict[int, dict[str, int]]:
        return {k: dict(self._rules[k]) for k in sorted(self._rules, reverse=True)}

    def save_rules(self, thresholds: dict[str, int]) -> int:
        key = json.dumps(thresholds, sort_keys=True, allow_nan=False)
        if key in self._rule_index:
            return self._rule_index[key]
        rule_id = self._next_rule_id
        self._next_rule_id += 1
        self._rules[rule_id] = dict(thresholds)
        self._rule_index[key] = rule_id
        return rule_id

    def trend(self, version: str) -> pd.DataFrame:
        records: list[dict[str, Any]] = []
        ordered = sorted(self._runs.items(), key=lambda pair: (pair[1][0].period, pair[0]))
        for run_id, (analysis, _) in ordered:
            if analysis.version != version:
                continue
            for row in analysis.summary().to_dict("records"):
                records.append(
                    {
                        "period": analysis.period,
                        "id": run_id,
                        "cluster": int(row["Cluster"]),
                        "percentage": float(row["Percent"]),
                    }
                )
        return pd.DataFrame(records, columns=["period", "id", "cluster", "percentage"])

    def customer(self, code: str) -> pd.DataFrame:
        records: list[dict[str, Any]] = []
        ordered = sorted(self._runs.items(), key=lambda pair: (pair[1][0].period, pair[0]))
        for run_id, (analysis, _) in ordered:
            matched = analysis.rows.loc[analysis.rows["CUST_ID"] == code]
            if matched.empty:
                continue
            summary = analysis.summary().set_index("Cluster")
            for _, row in matched.iterrows():
                cluster = int(row["Cluster"])
                means = summary.loc[cluster].drop(labels=["Count", "Percent"]).to_dict()
                record = row.to_dict()
                record.update(
                    period=analysis.period,
                    run=run_id,
                    version=analysis.version,
                    means=means,
                )
                records.append(record)
        return pd.DataFrame(records)


__all__ = [
    "AnalysisRepository",
    "InMemoryAnalysisRepository",
    "SQLiteAnalysisRepository",
]
