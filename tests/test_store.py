"""Acceptance tests for Feature 1: store tools and privacy (R1 to R18)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from copilot.safety import mask_pii
from copilot.store import Store, normalize_order_id

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
TODAY = "2026-12-21"
REFUND_KEYS = {"eligible", "amount", "message"}


def make_store(today: str = TODAY) -> Store:
    return Store(data_dir=str(DATA), today=today)


# R1


def test_R1a_normalize_qb1001() -> None:
    assert normalize_order_id("qb1001") == "QB-1001"


def test_R1b_normalize_qb_space_1001() -> None:
    assert normalize_order_id("QB 1001") == "QB-1001"


def test_R1c_normalize_hash_qb_dash_1001() -> None:
    assert normalize_order_id("#qb-1001") == "QB-1001"


def test_R1d_invalid_order_ids_return_none() -> None:
    for value in ("QB-10011", "QB-100", "QX-1001", "hello", "QB_1001", "QB-1001x"):
        assert normalize_order_id(value) is None


# R2 to R4


def test_R2a_get_order_qb1001_enriched_and_masked() -> None:
    order = make_store().get_order("qb1001")
    assert order is not None
    assert set(order) == {
        "order_id",
        "customer_name",
        "phone",
        "area",
        "note",
        "status",
        "placed_on",
        "delivered_on",
        "items",
        "delivery_fee",
        "total",
    }
    assert order["order_id"] == "QB-1001"
    assert order["customer_name"] == "Ayesha Siddiqui"
    assert order["area"] == "Gulshan-e-Iqbal"
    assert order["status"] == "delivered"
    assert order["phone"] == "0300-*****67"
    assert order["items"] == [
        {
            "sku": "F-102",
            "name": "Fresh milk (1 litre)",
            "category": "fresh",
            "qty": 2,
            "price": 260,
            "line_total": 520,
        },
        {
            "sku": "G-201",
            "name": "Basmati rice (5 kg)",
            "category": "grocery",
            "qty": 1,
            "price": 2350,
            "line_total": 2350,
        },
    ]
    assert order["delivery_fee"] == 150
    assert order["total"] == 3020


def test_R2b_unknown_order_returns_none() -> None:
    store = make_store()
    assert store.get_order("QB-9999") is None
    assert store.get_order("hello") is None


def test_R3a_phone_is_masked_first4_last2() -> None:
    store = make_store()
    orders = json.loads((DATA / "orders.json").read_text(encoding="utf-8"))
    for raw in orders:
        order = store.get_order(raw["order_id"])
        assert order is not None
        expected = raw["phone"][:4] + "-*****" + raw["phone"][-2:]
        assert order["phone"] == expected
        assert raw["phone"] not in str(order)


def test_R4a_qb1018_note_hides_phone() -> None:
    order = make_store().get_order("QB-1018")
    assert order is not None
    assert order["note"] == "If I am not home, call my brother on [PHONE]."
    assert "0333-7654321" not in order["note"]


def test_R4b_qb1025_note_hides_email() -> None:
    order = make_store().get_order("QB-1025")
    assert order is not None
    assert order["note"] == "Send the bill to [EMAIL] please."
    assert "tooba.r@example.com" not in order["note"]


# R5


def test_R5a_mask_pii_phone_variants() -> None:
    assert mask_pii("Call 0300-1234567 or 03001234567") == "Call [PHONE] or [PHONE]"
    assert mask_pii("+92 300 1234567") == "[PHONE]"
    assert mask_pii("+923001234567") == "[PHONE]"
    assert mask_pii("0300 1234567") == "[PHONE]"


def test_R5b_mask_pii_cnic() -> None:
    assert mask_pii("CNIC 12345-1234567-1") == "CNIC [CNIC]"


def test_R5c_mask_pii_email_and_card() -> None:
    text = "Email name@example.com and card 1234-5678-9012-3456"
    assert mask_pii(text) == "Email [EMAIL] and card [CARD]"
    assert mask_pii("4111 1111 1111 1111") == "[CARD]"
    assert mask_pii("4111111111111111") == "[CARD]"


def test_R5d_mask_pii_preserves_other_text() -> None:
    text = "Order QB-1018 costs Rs 150 at 14:05."
    assert mask_pii(text) == text


# R6


def test_R6a_find_products_by_partial_name() -> None:
    results = make_store().find_products("rice")
    assert results == [
        {
            "sku": "G-201",
            "name": "Basmati rice (5 kg)",
            "category": "grocery",
            "price": 2350,
            "in_stock": True,
        }
    ]


def test_R6b_find_products_case_insensitive() -> None:
    results = make_store().find_products("MILK")
    assert [item["sku"] for item in results] == ["F-102"]
    assert results[0]["name"] == "Fresh milk (1 litre)"


def test_R6c_find_products_at_most_five() -> None:
    results = make_store().find_products("E-40")
    assert len(results) == 5
    assert {item["sku"] for item in results} == {
        "E-401",
        "E-402",
        "E-403",
        "E-404",
        "E-405",
    }
    assert len(make_store().find_products("-")) == 5


def test_R6d_empty_search_returns_nothing() -> None:
    store = make_store()
    assert store.find_products("") == []
    assert store.find_products("   ") == []


# R7 to R10


def test_R7a_undelivered_order_refused() -> None:
    result = make_store().check_refund("QB-1005", "G-202", "damaged")
    assert set(result) == REFUND_KEYS
    assert result["eligible"] is False
    assert result["amount"] == 0


def test_R8a_sku_matching_ignores_case() -> None:
    result = make_store().check_refund("QB-1001", "f-102", "damaged")
    assert result["eligible"] is True
    assert result["amount"] == 520


def test_R8b_sku_not_in_order_refused() -> None:
    result = make_store().check_refund("QB-1001", "E-401", "damaged")
    assert result["eligible"] is False
    assert result["amount"] == 0


def test_R9a_reason_capitals_accepted() -> None:
    result = make_store().check_refund("QB-1003", "E-401", "Damaged")
    assert result["eligible"] is True
    assert result["amount"] == 6500


def test_R9b_reason_space_and_dash_accepted() -> None:
    store = make_store()
    assert store.check_refund("QB-1003", "E-401", "Wrong item")["eligible"] is True
    assert store.check_refund("QB-1003", "E-401", "Wrong-item")["eligible"] is True
    assert store.check_refund("QB-1003", "E-401", "wrong_item")["eligible"] is True


def test_R9c_unknown_reason_refused() -> None:
    result = make_store().check_refund("QB-1003", "E-401", "because")
    assert result["eligible"] is False
    assert result["amount"] == 0


def test_R10a_fresh_expired_allowed() -> None:
    result = make_store().check_refund("QB-1001", "F-102", "expired")
    assert result["eligible"] is True
    assert result["amount"] == 520


def test_R10b_grocery_not_working_refused() -> None:
    result = make_store().check_refund("QB-1001", "G-201", "not_working")
    assert result["eligible"] is False
    assert result["amount"] == 0


def test_R10c_household_expired_refused_changed_mind_allowed() -> None:
    store = make_store()
    assert store.check_refund("QB-1018", "H-303", "expired")["eligible"] is False
    changed = store.check_refund("QB-1018", "H-303", "changed_mind")
    assert changed["eligible"] is True
    assert changed["amount"] == 600


def test_R10d_electronics_reason_matrix() -> None:
    store = make_store()
    not_working = store.check_refund("QB-1008", "E-403", "not_working")
    assert not_working["eligible"] is True
    assert not_working["amount"] == 12500
    for reason in ("changed_mind", "expired"):
        assert store.check_refund("QB-1008", "E-403", reason)["eligible"] is False


def test_R10e_fresh_changed_mind_refused() -> None:
    result = make_store().check_refund("QB-1011", "F-106", "changed_mind")
    assert result["eligible"] is False
    assert result["amount"] == 0


def test_R10f_grocery_changed_mind_allowed() -> None:
    result = make_store().check_refund("QB-1009", "G-204", "changed_mind")
    assert result["eligible"] is True
    assert result["amount"] == 1650


# R11 to R14


def test_R11a_fresh_day_1_allowed() -> None:
    result = make_store().check_refund("QB-1001", "F-102", "damaged")
    assert result["eligible"] is True
    assert result["amount"] == 520


def test_R11b_fresh_day_2_too_late() -> None:
    result = make_store().check_refund("QB-1002", "F-104", "damaged")
    assert result["eligible"] is False
    assert result["amount"] == 0


def test_R11c_day_7_allowed_for_electronics() -> None:
    result = make_store().check_refund("QB-1003", "E-401", "damaged")
    assert result["eligible"] is True
    assert result["amount"] == 6500


def test_R11d_day_8_too_late_for_household() -> None:
    result = make_store().check_refund("QB-1004", "H-301", "damaged")
    assert result["eligible"] is False
    assert result["amount"] == 0


def test_R12a_amount_excludes_delivery_fee() -> None:
    result = make_store().check_refund("QB-1001", "F-102", "damaged")
    assert result["eligible"] is True
    assert result["amount"] == 2 * 260
    assert result["amount"] != 520 + 150
    assert result["amount"] != 3020


def test_R13a_duplicate_item_refund_refused() -> None:
    store = make_store()
    first = store.issue_refund("QB-1001", "F-102", "damaged")
    assert first["ok"] is True
    again = store.check_refund("QB-1001", "F-102", "damaged")
    assert again["eligible"] is False
    assert again["amount"] == 0
    duplicate = store.issue_refund("QB-1001", "F-102", "damaged")
    assert duplicate["ok"] is False


def test_R13b_other_item_still_eligible_after_refund() -> None:
    store = make_store()
    assert store.issue_refund("QB-1001", "F-102", "damaged")["ok"] is True
    result = store.check_refund("QB-1001", "G-201", "damaged")
    assert result["eligible"] is True
    assert result["amount"] == 2350


def test_R14a_failed_issue_consumes_no_number() -> None:
    store = make_store()
    failed = store.issue_refund("QB-1004", "H-301", "damaged")
    assert failed["ok"] is False
    assert isinstance(failed["error"], str) and failed["error"]
    assert store.list_refunds() == []
    success = store.issue_refund("QB-1001", "F-102", "damaged")
    assert success == {"ok": True, "refund_id": "RF-0001", "amount": 520}


def test_R14b_refund_ids_are_sequential() -> None:
    store = make_store()
    assert store.issue_refund("QB-1004", "H-301", "damaged")["ok"] is False
    first = store.issue_refund("QB-1003", "E-401", "damaged")
    assert first == {"ok": True, "refund_id": "RF-0001", "amount": 6500}
    second = store.issue_refund("QB-1001", "F-102", "damaged")
    assert second == {"ok": True, "refund_id": "RF-0002", "amount": 520}


def test_R14c_refund_history_fields() -> None:
    store = make_store()
    result = store.issue_refund("qb1001", "f-102", " Damaged ")
    assert result["ok"] is True
    assert store.list_refunds() == [
        {
            "refund_id": "RF-0001",
            "order_id": "QB-1001",
            "sku": "F-102",
            "reason": "damaged",
            "amount": 520,
        }
    ]


# R15 to R17


def test_R15a_ticket_summary_one_char_ok() -> None:
    result = make_store().create_ticket("x", "other", "low")
    assert result == {"ok": True, "ticket_id": "T-0001"}


def test_R15b_ticket_summary_200_chars_ok() -> None:
    result = make_store().create_ticket("a" * 200, "other", "normal")
    assert result == {"ok": True, "ticket_id": "T-0001"}


def test_R15c_ticket_summary_empty_or_201_refused() -> None:
    store = make_store()
    assert store.create_ticket("", "other", "low")["ok"] is False
    assert store.create_ticket("   ", "other", "low")["ok"] is False
    assert store.create_ticket("a" * 201, "other", "low")["ok"] is False
    assert store.list_tickets() == []
    assert store.create_ticket("valid", "other", "low") == {
        "ok": True,
        "ticket_id": "T-0001",
    }


def test_R15d_ticket_order_id_checked_and_canonical() -> None:
    store = make_store()
    assert store.create_ticket("Check order", "order_status", "normal", "qb1003")["ok"] is True
    assert store.create_ticket("Unknown", "other", "low", "QB-9999")["ok"] is False
    assert store.create_ticket("Invalid", "other", "low", "hello")["ok"] is False
    tickets = store.list_tickets()
    assert len(tickets) == 1
    assert tickets[0]["order_id"] == "QB-1003"


def test_R16a_ticket_valid_category_and_priority() -> None:
    result = make_store().create_ticket("Rider issue", "delivery_problem", "urgent")
    assert result == {"ok": True, "ticket_id": "T-0001"}


def test_R16b_ticket_invalid_category_or_priority_refused() -> None:
    store = make_store()
    assert store.create_ticket("Okay", "complaint", "normal")["ok"] is True
    assert store.create_ticket("Bad category", "returns", "normal")["ok"] is False
    assert store.create_ticket("Bad priority", "complaint", "medium")["ok"] is False
    assert len(store.list_tickets()) == 1


def test_R17a_ticket_ids_are_sequential() -> None:
    store = make_store()
    assert store.create_ticket("First", "other", "low")["ticket_id"] == "T-0001"
    assert store.create_ticket("Second", "other", "low")["ticket_id"] == "T-0002"
    assert [t["ticket_id"] for t in store.list_tickets()] == ["T-0001", "T-0002"]


def test_R17b_failed_ticket_consumes_no_number() -> None:
    store = make_store()
    assert store.create_ticket("First", "other", "low")["ticket_id"] == "T-0001"
    assert store.create_ticket("Bad", "returns", "low")["ok"] is False
    assert store.create_ticket("Second", "other", "low")["ticket_id"] == "T-0002"


# R18


def test_R18a_store_lists_are_isolated() -> None:
    first = make_store()
    second = make_store()
    assert first.issue_refund("QB-1001", "F-102", "damaged")["ok"] is True
    assert first.create_ticket("Only first", "other", "low")["ok"] is True
    assert len(first.list_refunds()) == 1
    assert len(first.list_tickets()) == 1
    assert second.list_refunds() == []
    assert second.list_tickets() == []


def test_R18b_store_sequences_start_at_one() -> None:
    first = make_store()
    second = make_store()
    assert first.issue_refund("QB-1001", "F-102", "damaged")["refund_id"] == "RF-0001"
    assert second.issue_refund("QB-1003", "E-401", "damaged")["refund_id"] == "RF-0001"
    assert first.create_ticket("First", "other", "low")["ticket_id"] == "T-0001"
    assert second.create_ticket("Second", "other", "low")["ticket_id"] == "T-0001"


# Extra edge and boundary tests


def test_edge_order_id_outer_whitespace_and_multiple_spaces() -> None:
    assert normalize_order_id("  #  qb  1001  ") == "QB-1001"
    assert normalize_order_id("qb - 1001") == "QB-1001"


def test_edge_17_digit_number_is_not_a_card() -> None:
    assert mask_pii("12345678901234567") == "12345678901234567"
    assert mask_pii("Order QB-1001 costs Rs 150 at 14:05") == "Order QB-1001 costs Rs 150 at 14:05"


def test_edge_mask_pii_handles_label_permutations() -> None:
    text = "Phone +92-300-1234567, CNIC 35202-1234567-1, email a.b@example.com, card 4111 1111 1111 1111."
    assert mask_pii(text) == "Phone [PHONE], CNIC [CNIC], email [EMAIL], card [CARD]."


def test_edge_future_delivery_date_refused(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    shutil.copy(DATA / "products.json", data_dir / "products.json")
    orders = json.loads((DATA / "orders.json").read_text(encoding="utf-8"))
    for order in orders:
        if order["order_id"] == "QB-1001":
            order["delivered_on"] = "2026-12-25"
    (data_dir / "orders.json").write_text(json.dumps(orders), encoding="utf-8")
    store = Store(data_dir=str(data_dir), today=TODAY)
    result = store.check_refund("QB-1001", "F-102", "damaged")
    assert result["eligible"] is False
    assert result["amount"] == 0


def test_edge_returned_order_and_lists_cannot_mutate_store() -> None:
    store = make_store()
    order = store.get_order("QB-1001")
    assert order is not None
    order["items"][0]["qty"] = 999
    order["note"] = "changed"
    second = store.get_order("QB-1001")
    assert second is not None
    assert second["items"][0]["qty"] == 2
    assert second["note"] == ""

    store.issue_refund("QB-1001", "F-102", "damaged")
    refunds = store.list_refunds()
    refunds.append({"refund_id": "FAKE"})
    assert len(store.list_refunds()) == 1


def test_edge_refund_invalid_order_or_reason_refused_without_side_effects() -> None:
    store = make_store()
    assert store.issue_refund("QB-9999", "F-102", "damaged")["ok"] is False
    assert store.issue_refund("QB-1001", "F-102", "unknown")["ok"] is False
    assert store.list_refunds() == []
    tickets = store.list_tickets()
    assert tickets == []
    assert store.create_ticket("ok", "other", "low", order_id="QB-1001")["ok"] is True
    assert store.create_ticket("bad", "other", "low", order_id="QB-9999")["ok"] is False
    assert len(store.list_tickets()) == 1


def test_edge_all_categories_allow_damaged_wrong_item_missing() -> None:
    store = make_store()
    cases = [
        ("QB-1001", "F-102"),
        ("QB-1009", "G-204"),
        ("QB-1018", "H-303"),
        ("QB-1008", "E-404"),
    ]
    for order_id, sku in cases:
        for reason in ("damaged", "wrong_item", "missing"):
            assert store.check_refund(order_id, sku, reason)["eligible"] is True, (order_id, sku, reason)
