"""Read-only synthetic datasets. No real customers, accounts or external APIs."""
import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


class SyntheticOrderTools:
    def __init__(self, data_dir: Path = DATA_DIR):
        self.orders = self._load(data_dir / "orders.json")
        self.carriers = self._load(data_dir / "carrier_status.json")
        self.warehouse = self._load(data_dir / "warehouse_status.json")

    @staticmethod
    def _load(path: Path) -> dict:
        with path.open(encoding="utf-8") as f:
            return json.load(f)

    def get_order(self, order_id: str) -> dict | None:
        return self.orders.get(order_id)

    def get_carrier(self, order_id: str) -> dict | None:
        return self.carriers.get(order_id)

    def get_warehouse(self, order_id: str) -> dict | None:
        return self.warehouse.get(order_id)
