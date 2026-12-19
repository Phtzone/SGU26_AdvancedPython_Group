"""Generate two reproducible simulated periods from the supplied snapshot."""
import argparse

import numpy as np
import pandas as pd

from src.models import SAMPLE, ROOT


def simulate(data: pd.DataFrame, random_seed=42):
    rng = np.random.default_rng(random_seed)
    for period in ("2026-02", "2026-03"):
        count = max(1, len(data) // 20)
        data = data.sample(frac=1, random_state=rng).reset_index(drop=True)
        data.loc[:count - 1, "CUST_ID"] = [f"SIM-{period}-{i:04}" for i in range(count)]
        spending = rng.lognormal(0, 0.8, len(data))
        for col in ("PURCHASES", "ONEOFF_PURCHASES", "INSTALLMENTS_PURCHASES"):
            data[col] = (data[col] * spending).round(2)
        for col in ("BALANCE", "PAYMENTS", "CASH_ADVANCE"):
            data[col] = (data[col] * rng.lognormal(0, 0.7, len(data))).round(2)
        yield period, data.copy()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--random_seed", type=int, default=42)
    args = parser.parse_args()
    target = ROOT / "data/demo"
    target.mkdir(exist_ok=True)
    for month, frame in simulate(pd.read_csv(SAMPLE), args.random_seed):
        frame.to_csv(target / f"simulation-{month}.csv", index=False)
