"""Правки вычисляемого итога: согласная отбрасывается, противоречащая отклоняется."""

from uuid import NAMESPACE_URL, uuid5

import pytest

from app.domain import SnapshotV2
from worker.agent.contracts import ChangeProposal, ProposedAttributeChange
from worker.agent.proposal_apply import plan_approved_changes

ENTITY = "4b4b0000-0000-4000-8000-000000000001"
REF = "4b4b0000-0000-4000-8000-000000000002"
DOCUMENT = "4b4b0000-0000-4000-8000-000000000003"
KIND = "/attributes/hours_by_kind/практические занятия"
TOTAL = "/attributes/hours_total"


def _snapshot(*, calculated=True):
    observed = {"value": 154}
    if calculated:
        observed["calculated"] = True
    return SnapshotV2.model_validate(
        {
            "document_ids": [DOCUMENT],
            "entities": [
                {
                    "id": ENTITY,
                    "kind": "discipline",
                    "attributes": {
                        "name": "Глубокое обучение",
                        "hours_total": 154,
                        "hours_by_kind": {
                            "лекции": 28,
                            "практические занятия": 38,
                            "сам.раб. с использованием методических материалов": 88,
                        },
                    },
                    "source_ref_ids": [REF],
                }
            ],
            "source_refs": [
                {"id": REF, "document_id": DOCUMENT, "locator": '{"table":2,"row":8}'}
            ],
            "source_links": [
                {
                    "id": str(uuid5(NAMESPACE_URL, "total")),
                    "target_kind": "entity",
                    "target_id": ENTITY,
                    "field_path": TOTAL,
                    "source_ref_id": REF,
                    "observed_value": observed,
                },
                {
                    "id": str(uuid5(NAMESPACE_URL, "kind")),
                    "target_kind": "entity",
                    "target_id": ENTITY,
                    "field_path": KIND,
                    "source_ref_id": REF,
                    "observed_value": {"value": 38, "unit": "ч"},
                },
            ],
        }
    )


def _change(field_path, old, new):
    return ProposedAttributeChange(
        target_kind="entity",
        target_id=ENTITY,
        field_path=field_path,
        expected_old_value=old,
        new_value=new,
        reason="по плану",
        source_ref_ids=[REF],
    )


def _plan(*changes):
    return ChangeProposal(
        kind="change_proposal", summary="Согласование с планом", changes=list(changes)
    )


def test_consistent_total_edit_is_dropped_and_kinds_kept():
    snapshot = _snapshot()

    approved = plan_approved_changes(
        snapshot,
        _plan(
            _change("hours_by_kind/практические занятия", 38, 28),
            _change("hours_total", 154, 144),
        ),
    )

    assert [change.field_path for change in approved] == [KIND]
    assert approved[0].new_value == 28


def test_contradicting_total_edit_rejects_the_plan():
    snapshot = _snapshot()

    with pytest.raises(Exception, match="рассчитывается автоматически"):
        plan_approved_changes(
            snapshot,
            _plan(
                _change("hours_by_kind/практические занятия", 38, 28),
                _change("hours_total", 154, 200),
            ),
        )


def test_total_edit_without_kind_edits_rejects_with_the_current_sum():
    snapshot = _snapshot()

    with pytest.raises(Exception, match="получается 154"):
        plan_approved_changes(snapshot, _plan(_change("hours_total", 154, 144)))


def test_plain_total_edit_is_kept():
    snapshot = _snapshot(calculated=False)

    approved = plan_approved_changes(snapshot, _plan(_change("hours_total", 154, 144)))

    assert [change.field_path for change in approved] == [TOTAL]
