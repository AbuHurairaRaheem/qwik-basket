"""Store data, products, refunds and tickets for QuickBasket (R1 to R18).

This module is plain Python and never creates or calls an AI model. Refund
eligibility and repeat checks are kept here so the copilot cannot bypass them
with model instructions (G10).
"""

from __future__ import annotations

import copy
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from copilot.config import store_today
from copilot.safety import mask_pii

__all__ = ["Store", "normalize_order_id"]

_ORDER_ID_RE = re.compile(r"\s*#?\s*qb[\s-]*(\d{4})\s*", re.IGNORECASE)
_REASON_RE = re.compile(r"[\s-]+")

_ALLOWED_REASONS = (
    "damaged",
    "wrong_item",
    "missing",
    "expired",
    "not_working",
    "changed_mind",
)

_CATEGORY_REASONS: dict[str, set[str]] = {
    "fresh": {"damaged", "wrong_item", "missing", "expired"},
    "grocery": {"damaged", "wrong_item", "missing", "expired", "changed_mind"},
    "household": {"damaged", "wrong_item", "missing", "changed_mind"},
    "electronics": {"damaged", "wrong_item", "missing", "not_working"},
}

_TICKET_CATEGORIES = {
    "order_status",
    "refund",
    "delivery_problem",
    "product_question",
    "complaint",
    "other",
}
_TICKET_PRIORITIES = {"low", "normal", "high", "urgent"}


def normalize_order_id(text: str) -> str | None:
    """Return the canonical order ID (``QB-1001``) or ``None`` when invalid (R1)."""
    if not isinstance(text, str):
        return None
    match = _ORDER_ID_RE.fullmatch(text)
    if match is None:
        return None
    return f"QB-{match.group(1)}"


def _normalize_reason(reason: str) -> str | None:
    """Normalize a refund reason or return ``None`` when it is not allowed (R9)."""
    if not isinstance(reason, str):
        return None
    normalized = _REASON_RE.sub("_", reason.strip().casefold())
    return normalized if normalized in _ALLOWED_REASONS else None


def _mask_phone(phone: str) -> str:
    """Show only the first 4 and last 2 digits of a phone number (R3)."""
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) < 6:
        return "*****"
    return f"{digits[:4]}-*****{digits[-2:]}"


class Store:
    """One QuickBasket store loaded from the supplied fictional JSON data."""

    def __init__(self, data_dir: str | Path = "data", today: str | None = None) -> None:
        """Load orders and products; each instance gets its own empty state (R18)."""
        self.data_dir = Path(data_dir)
        self.today = today or store_today()

        raw_products: list[dict[str, Any]] = json.loads(
            (self.data_dir / "products.json").read_text(encoding="utf-8")
        )
        raw_orders: list[dict[str, Any]] = json.loads(
            (self.data_dir / "orders.json").read_text(encoding="utf-8")
        )

        self._products: list[dict[str, Any]] = [
            dict(product) for product in raw_products
        ]
        self._products_by_sku: dict[str, dict[str, Any]] = {
            str(product["sku"]).upper(): product for product in self._products
        }

        self._orders: dict[str, dict[str, Any]] = {}
        for raw in raw_orders:
            order_id = normalize_order_id(str(raw.get("order_id", "")))
            if order_id is None:
                continue
            items: list[dict[str, Any]] = []
            for raw_item in raw.get("items", []):
                sku_key = str(raw_item["sku"]).upper()
                product = self._products_by_sku.get(sku_key, {})
                qty = int(raw_item["qty"])
                price = int(raw_item["price"])
                items.append(
                    {
                        "sku": str(raw_item["sku"]),
                        "name": str(product.get("name", raw_item["sku"])),
                        "category": str(product.get("category", "")),
                        "qty": qty,
                        "price": price,
                        "line_total": qty * price,
                    }
                )
            self._orders[order_id] = {
                "order_id": order_id,
                "customer_name": str(raw.get("customer_name", "")),
                "phone": _mask_phone(str(raw.get("phone", ""))),
                "area": str(raw.get("area", "")),
                "note": mask_pii(str(raw.get("note", ""))),
                "status": str(raw.get("status", "")),
                "placed_on": raw.get("placed_on"),
                "delivered_on": raw.get("delivered_on"),
                "items": items,
                "delivery_fee": int(raw.get("delivery_fee", 0)),
                "total": int(raw.get("total", 0)),
            }

        self._refunds: list[dict[str, Any]] = []
        self._tickets: list[dict[str, Any]] = []

    def get_order(self, order_id: str) -> dict[str, Any] | None:
        """Look up an order in any accepted form and return its masked detail (R1-R4)."""
        key = normalize_order_id(order_id)
        if key is None:
            return None
        order = self._orders.get(key)
        if order is None:
            return None
        return copy.deepcopy(order)

    def find_products(self, query: str) -> list[dict[str, Any]]:
        """Find at most five products whose name or SKU contains ``query`` (R6)."""
        if not isinstance(query, str):
            return []
        needle = query.strip().casefold()
        if not needle:
            return []
        results: list[dict[str, Any]] = []
        for product in self._products:
            name = str(product.get("name", ""))
            sku = str(product.get("sku", ""))
            if needle in name.casefold() or needle in sku.casefold():
                results.append(
                    {
                        "sku": sku,
                        "name": name,
                        "category": str(product.get("category", "")),
                        "price": int(product.get("price", 0)),
                        "in_stock": bool(product.get("in_stock", False)),
                    }
                )
                if len(results) >= 5:
                    break
        return results

    def _validate_refund(
        self, order_id: str, sku: str, reason: str
    ) -> tuple[dict[str, Any] | None, str]:
        """Check every refund rule and return the valid details or an error (R7-R13)."""
        key = normalize_order_id(order_id)
        if key is None:
            return None, "Order not found."
        order = self._orders.get(key)
        if order is None:
            return None, "Order not found."

        if order["status"] != "delivered":
            return None, "Only delivered orders can be refunded."

        sku_key = sku.strip().upper() if isinstance(sku, str) else ""
        item = next(
            (
                line
                for line in order["items"]
                if str(line["sku"]).upper() == sku_key
            ),
            None,
        )
        if item is None:
            return None, "Item not found in this order."

        normalized_reason = _normalize_reason(reason)
        if normalized_reason is None:
            return None, "Unknown refund reason."

        category = item["category"]
        allowed = _CATEGORY_REASONS.get(category, set())
        if normalized_reason not in allowed:
            return None, (
                f"Reason '{normalized_reason}' is not allowed for {category} items."
            )

        delivered_on = order.get("delivered_on")
        if not isinstance(delivered_on, str):
            return None, "Order has no delivery date."
        try:
            delivered_date = date.fromisoformat(delivered_on)
            today_date = date.fromisoformat(self.today)
        except ValueError:
            return None, "Order has an invalid delivery date."
        age_days = (today_date - delivered_date).days
        if age_days < 0:
            return None, "Order has not been delivered yet."
        limit_days = 1 if category == "fresh" else 7
        if age_days > limit_days:
            return None, (
                f"Refund period has passed: {age_days} days since delivery, "
                f"limit is {limit_days} day(s)."
            )

        already_refunded = any(
            refund["order_id"] == order["order_id"]
            and str(refund["sku"]).upper() == str(item["sku"]).upper()
            for refund in self._refunds
        )
        if already_refunded:
            return None, "This item has already been refunded."

        amount = int(item["qty"]) * int(item["price"])
        return {
            "order_id": order["order_id"],
            "sku": item["sku"],
            "reason": normalized_reason,
            "amount": amount,
        }, ""

    def check_refund(self, order_id: str, sku: str, reason: str) -> dict[str, Any]:
        """Say whether an item line is eligible and for how much (R7-R13)."""
        details, error = self._validate_refund(order_id, sku, reason)
        if details is None:
            return {"eligible": False, "amount": 0, "message": error}
        return {
            "eligible": True,
            "amount": details["amount"],
            "message": f"Eligible for a refund of Rs {details['amount']}.",
        }

    def issue_refund(self, order_id: str, sku: str, reason: str) -> dict[str, Any]:
        """Recheck and issue a refund with the next sequential ID (R14)."""
        details, error = self._validate_refund(order_id, sku, reason)
        if details is None:
            return {"ok": False, "error": error}

        refund_id = f"RF-{len(self._refunds) + 1:04d}"
        self._refunds.append(
            {
                "refund_id": refund_id,
                "order_id": details["order_id"],
                "sku": details["sku"],
                "reason": details["reason"],
                "amount": details["amount"],
            }
        )
        return {"ok": True, "refund_id": refund_id, "amount": details["amount"]}

    def create_ticket(
        self,
        summary: str,
        category: str,
        priority: str,
        order_id: str | None = None,
    ) -> dict[str, Any]:
        """Validate and create a ticket with the next sequential ID (R15-R17)."""
        if not isinstance(summary, str) or not (1 <= len(summary) <= 200):
            return {"ok": False, "error": "Summary must be 1 to 200 characters."}
        if category not in _TICKET_CATEGORIES:
            return {"ok": False, "error": "Invalid ticket category."}
        if priority not in _TICKET_PRIORITIES:
            return {"ok": False, "error": "Invalid ticket priority."}

        canonical_order: str | None = None
        if order_id is not None and str(order_id).strip() != "":
            canonical_order = normalize_order_id(order_id)
            if canonical_order is None or canonical_order not in self._orders:
                return {"ok": False, "error": "Order not found."}

        ticket_id = f"T-{len(self._tickets) + 1:04d}"
        self._tickets.append(
            {
                "ticket_id": ticket_id,
                "summary": summary,
                "category": category,
                "priority": priority,
                "order_id": canonical_order,
            }
        )
        return {"ok": True, "ticket_id": ticket_id}

    def list_tickets(self) -> list[dict[str, Any]]:
        """Return a copy of the tickets created in this store."""
        return copy.deepcopy(self._tickets)

    def list_refunds(self) -> list[dict[str, Any]]:
        """Return a copy of the refunds issued in this store."""
        return copy.deepcopy(self._refunds)
