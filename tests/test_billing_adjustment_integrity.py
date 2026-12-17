"""Synthetic regression coverage for receipt-backed billing adjustments."""

from datetime import date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database import Base
from backend.models import Payment, PaymentBilling, Property, PropertyBilling
from backend.services import billing_service as billing
from backend.services.property_service import _sync_financial_records, save_property
from scripts.phase6_financial_reconciliation_preflight import (
    assemble_report,
    collect_reconciliation_snapshot,
)


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, autoflush=False)() as session:
        session.add(
            Property(
                id=1,
                td_number="06-0001-DEMO",
                owner_name="DEMO",
                assessed_value=100000,
                effectivity_date="2023",
                tax_year="2023",
                version=1,
            )
        )
        session.commit()
        yield session
    engine.dispose()


def post(db, number, year, cash, penalty="0", discount="0"):
    _sync_financial_records(
        1,
        {
            "Owner Name": "DEMO",
            "Tax Year": year,
            "Assessed Value": "100000",
            "OR Number": number,
            "OR Date": "2023-01-01",
            "Amount Paid": cash,
            "Penalty": penalty,
            "Discount": discount,
        },
        db,
    )
    db.commit()


def mismatch_count(db):
    return collect_reconciliation_snapshot(db)["integrity_counts"][
        "billing_charge_summary_mismatch"
    ]


def receipts(db):
    return [
        db.query(*model.__table__.columns).order_by(model.id).all()
        for model in (Payment, PaymentBilling)
    ]


@pytest.mark.parametrize(
    "fields",
    [{}, {"Penalty": "0", "Discount": "0"}, {"Penalty": "99", "Discount": "88"}],
)
def test_property_edits_preserve_installments_and_assessment_changes(db, fields):
    post(db, "1000001", "2023", "500", discount="12.50")
    post(db, "1000002", "2023", "300", penalty="2.10")
    before = receipts(db)
    assert mismatch_count(db) == 0
    save_property(
        {
            "TD Number": "06-0001-DEMO",
            "Owner Name": "DEMO EDITED",
            "Assessed Value": "110000",
            "Tax Year": "2023",
            "Effectivity Date": "2023",
            "version": 1,
            **fields,
        },
        editing_id=1,
        user={"id": 1, "username": "tester"},
        db_session=db,
    )
    row = db.query(PropertyBilling).filter_by(property_id=1, tax_year=2023).one()
    assert row.assessed_value == 110000
    assert (row.penalty, row.discount) == (Decimal("2.10"), Decimal("12.50"))
    assert row.amount_paid == 800
    assert receipts(db) == before
    assert mismatch_count(db) == 0


def test_partial_payment_cannot_clear_a_paid_year_that_received_no_new_cash(db):
    post(db, "1000001", "2024", "500", discount="12.50")
    post(db, "1000002", "2023,2024", "300")
    row = db.query(PropertyBilling).filter_by(tax_year=2024).one()
    assert (row.amount_paid, row.discount) == (500, Decimal("12.50"))
    assert mismatch_count(db) == 0


def test_same_year_installments_keep_both_receipts(db):
    post(db, "1000001", "2023", "500", discount="12.50")
    post(db, "1000002", "2023", "300", penalty="2.10")
    row = db.query(PropertyBilling).one()
    assert (row.amount_paid, row.penalty, row.discount) == (
        800,
        Decimal("2.10"),
        Decimal("12.50"),
    )
    assert mismatch_count(db) == 0


def test_split_adjustments_agree_across_gate_and_repair_without_hiding_drift(db):
    post(db, "1000001", "2023-2025", "5900", penalty="12.02", discount="20.01")
    rows = db.query(PropertyBilling).order_by(PropertyBilling.tax_year).all()
    assert [r.penalty for r in rows] == [
        Decimal("4.00"),
        Decimal("4.01"),
        Decimal("4.01"),
    ]
    assert [r.discount for r in rows] == [Decimal("6.67")] * 3
    before = receipts(db)
    assert mismatch_count(db) == 0
    assert (
        billing.repair_payment_billing_allocations(db_session=db)[
            "stale_billing_summaries"
        ]
        == 0
    )
    rows[1].penalty -= Decimal("0.01")
    db.commit()
    snapshot = collect_reconciliation_snapshot(db)
    assert snapshot["integrity_counts"]["billing_charge_summary_mismatch"] == 1
    report = assemble_report(snapshot, audit={"status": "verified"})
    assert any(
        f["code"] == "BILLING_CHARGE_SUMMARY_MISMATCH" and f["blocking"]
        for f in report["findings"]
    )
    review = billing.repair_payment_billing_allocations(db_session=db)
    assert review["stale_billing_summaries"] == 1
    assert mismatch_count(db) == 1
    assert receipts(db) == before


def test_property_statement_counts_split_discount_only_once(db):
    post(db, "1000001", "2023,2024", "3800", discount="200")
    rows = billing.get_property_billing_history(
        property_id=1, as_of_date=date(2023, 1, 1), db_session=db
    )
    assert len(rows) == 2
    assert [r[5] for r in rows] == [100, 100]


@pytest.mark.parametrize("search", [None, "06-0001-DEMO"])
def test_worklist_sees_only_unpaid_balance_after_split_discount(db, search):
    post(db, "1000001", "2023,2024", "3750", discount="200")
    result = billing.get_collections_worklist(
        search=search, as_of_date=date(2024, 1, 1), db_session=db
    )
    # 1900 applied in 2023. In 2024: 2000 - 100 discount - 1850 cash,
    # plus 2% of the remaining 50 for January.
    assert result["summary"]["total_balance"] == 51
    assert result["items"][0]["balance"] == 51


def test_edit_does_not_repair_existing_drift_or_trust_an_empty_paid_cache(db):
    post(db, "1000001", "2023", "500", discount="12.50")
    row = db.query(PropertyBilling).one()
    row.amount_paid = 0
    row.discount = Decimal("8.50")
    db.commit()
    before = receipts(db)
    result = billing.sync_property_billing(1, 2023, 100000, 0, db_session=db)
    db.commit()
    assert row.amount_paid == 0 and row.discount == Decimal("8.50")
    assert result["discount"] == 8.50
    assert result["total_amount"] == 1991.50
    assert receipts(db) == before
    assert mismatch_count(db) == 1


def test_unlinked_assessment_still_accepts_manual_charges(db):
    billing.sync_property_billing(1, 2023, 100000, 0, db_session=db)
    billing.sync_property_billing(1, 2023, 110000, 22, 33, db_session=db)
    db.commit()
    row = db.query(PropertyBilling).one()
    assert (row.assessed_value, row.penalty, row.discount) == (110000, 22, 33)
    assert mismatch_count(db) == 0


def test_desktop_update_with_inferred_tax_year_preserves_discounts(db):
    from inspect import unwrap

    from backend.routes.properties import update_property
    from backend.schemas import PropertySaveSchema

    post(db, "1000001", "2023", "1800", discount="200")
    row = db.query(PropertyBilling).one()
    row.updated_at = datetime(2023, 1, 1)
    db.commit()
    # The desktop omits the entire payment section. The PUT route infers
    # Tax Year from Effectivity Date even on an owner-only edit.
    data = PropertySaveSchema(
        td_number="06-0001-DEMO",
        owner_name="DEMO OWNER EDITED",
        effectivity_date="2023",
        assessed_value=100000,
        version=1,
    )
    result = unwrap(update_property)(
        request=None,
        property_id=1,
        data=data,
        current_user={"id": 1, "username": "tester"},
        db_session=db,
    )
    assert result["ok"]
    assert db.get(Property, 1).owner_name == "DEMO OWNER EDITED"
    db.refresh(row)
    assert row.discount == 200
    assert row.updated_at == datetime(2023, 1, 1)
    assert mismatch_count(db) == 0


def test_reversed_tax_years_use_the_same_cent_order_for_cash_and_adjustments(db):
    post(db, "1000001", "2024, 2023", "3999.99", discount="0.01")
    rows = db.query(PropertyBilling).order_by(PropertyBilling.tax_year).all()
    assert [(r.amount_paid, r.discount) for r in rows] == [
        (Decimal("2000.00"), Decimal("0.00")),
        (Decimal("1999.99"), Decimal("0.01")),
    ]
    assert db.query(Payment).one().tax_year == "2024, 2023"
    assert mismatch_count(db) == 0


def test_gate_checks_each_link_across_mixed_receipts_and_closed_accounts(db):
    post(db, "1000001", "2023-2025", "5000", penalty="0.01", discount="0.02")
    post(db, "1000002", "2025", "50", discount="0.10")
    rows = db.query(PropertyBilling).order_by(PropertyBilling.tax_year).all()
    assert [r.penalty for r in rows] == [Decimal("0.01"), 0, 0]
    assert [r.discount for r in rows] == [0, Decimal("0.01"), Decimal("0.11")]
    assert mismatch_count(db) == 0
    # Wrong distribution with the correct aggregate must still fail.
    rows[0].discount += Decimal("0.01")
    rows[1].discount -= Decimal("0.01")
    rows[2].is_archived = True
    rows[2].penalty = Decimal("0.02")
    db.get(Property, 1).deleted_at = datetime(2026, 1, 1)
    db.commit()
    assert mismatch_count(db) == 3
