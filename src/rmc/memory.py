"""Small, transparent SQLite-backed Beta-Bernoulli repair memory."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class RepairEstimate:
    successes: int
    attempts: int
    probability: float
    variance: float


class RepairMemory:
    """Store repair outcomes and estimate success with a Beta(1, 1) prior.

    The estimate is a planning signal, not a correctness probability. Keys are
    deliberately exact error-class/action pairs in RMC-01; contextual features
    can be added later without silently changing this baseline.
    """

    def __init__(self, database: str | Path = ":memory:") -> None:
        self._connection = sqlite3.connect(str(database))
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS repair_outcomes (
                error_class TEXT NOT NULL,
                action TEXT NOT NULL,
                successes INTEGER NOT NULL DEFAULT 0,
                attempts INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (error_class, action),
                CHECK (successes >= 0),
                CHECK (attempts >= successes)
            )
            """
        )
        self._connection.commit()

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> RepairMemory:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def record(self, error_class: str, action: str, *, success: bool) -> None:
        if not error_class.strip() or not action.strip():
            raise ValueError("error_class and action must be non-empty")
        self._connection.execute(
            """
            INSERT INTO repair_outcomes(error_class, action, successes, attempts)
            VALUES (?, ?, ?, 1)
            ON CONFLICT(error_class, action) DO UPDATE SET
                successes = successes + excluded.successes,
                attempts = attempts + 1
            """,
            (error_class, action, int(success)),
        )
        self._connection.commit()

    def estimate(self, error_class: str, action: str) -> RepairEstimate:
        row = self._connection.execute(
            """
            SELECT successes, attempts FROM repair_outcomes
            WHERE error_class = ? AND action = ?
            """,
            (error_class, action),
        ).fetchone()
        successes, attempts = (0, 0) if row is None else row
        alpha = successes + 1
        beta = attempts - successes + 1
        total = alpha + beta
        probability = alpha / total
        variance = (alpha * beta) / (total * total * (total + 1))
        return RepairEstimate(
            successes=successes,
            attempts=attempts,
            probability=probability,
            variance=variance,
        )

    def best_action(self, error_class: str, actions: tuple[str, ...]) -> tuple[str, RepairEstimate]:
        if not actions:
            raise ValueError("at least one candidate action is required")
        # Stable tie-breaking makes the baseline reproducible.
        ranked = [
            (action, self.estimate(error_class, action))
            for action in actions
        ]
        return max(ranked, key=lambda item: (item[1].probability, item[1].attempts, item[0]))
