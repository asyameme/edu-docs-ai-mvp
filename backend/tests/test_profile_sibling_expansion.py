"""Правка вида нагрузки разливается на профили-сиблинги той же дисциплины."""

from uuid import NAMESPACE_URL, uuid5

from app.domain import SnapshotV2
from worker.agent.contracts import ChangeProposal, ProposedAttributeChange
from worker.agent.proposal_apply import (
    expand_profile_siblings,
    plan_approved_changes,
    recalculate_calculated_totals,
)

ENTITY_TOP = "3a3a0000-0000-4000-8000-000000000001"
ENTITY_STD = "3a3a0000-0000-4000-8000-000000000002"
REF_TOP = "3a3a0000-0000-4000-8000-000000000003"
REF_STD = "3a3a0000-0000-4000-8000-000000000004"
DOCUMENT = "3a3a0000-0000-4000-8000-000000000005"

PATH = "/attributes/hours_by_kind/практические занятия"
LOCATOR_TOP = '{"table":2,"row":8}'
LOCATOR_STD = '{"table":2,"row":13}'


def _link_id(entity_id, kind):
    return str(uuid5(NAMESPACE_URL, f"{entity_id}:{kind}"))


def _entity(entity_id, ref_id, name, practical, *, total, calculated):
    observed_total = {"value": total}
    if calculated:
        observed_total["calculated"] = True
    return (
        {
            "id": entity_id,
            "kind": "discipline",
            "attributes": {
                "name": name,
                "hours_total": total,
                "hours_by_kind": {"лекции": 28, "практические занятия": practical},
            },
            "source_ref_ids": [ref_id],
        },
        [
            {
                "id": _link_id(entity_id, "total"),
                "target_kind": "entity",
                "target_id": entity_id,
                "field_path": "/attributes/hours_total",
                "source_ref_id": ref_id,
                "observed_value": observed_total,
            },
            {
                "id": _link_id(entity_id, "practical"),
                "target_kind": "entity",
                "target_id": entity_id,
                "field_path": PATH,
                "source_ref_id": ref_id,
                "observed_value": {"value": practical, "unit": "ч"},
            },
        ],
    )


def _snapshot(practical_std=38, name_std="Глубокое обучение", calculated=True):
    top, top_links = _entity(
        ENTITY_TOP, REF_TOP, "Глубокое обучение", 38, total=154, calculated=calculated
    )
    std, std_links = _entity(
        ENTITY_STD, REF_STD, name_std, practical_std, total=154, calculated=calculated
    )
    refs = [
        {"id": REF_TOP, "document_id": DOCUMENT, "locator": LOCATOR_TOP},
        {"id": REF_STD, "document_id": DOCUMENT, "locator": LOCATOR_STD},
    ]
    return SnapshotV2.model_validate(
        {
            "document_ids": [DOCUMENT],
            "entities": [top, std],
            "source_refs": refs,
            "source_links": top_links + std_links,
        }
    )


def _proposal(entity_id, ref_id):
    return ChangeProposal(
        kind="change_proposal",
        summary="Правка практических занятий",
        changes=[
            ProposedAttributeChange(
                target_kind="entity",
                target_id=entity_id,
                field_path="hours_by_kind/практические занятия",
                expected_old_value=38,
                new_value=28,
                reason="итог приводится к 144",
                source_ref_ids=[ref_id],
            )
        ],
    )


def _targets(changes):
    return [str(change.target_id) for change in changes]


def test_edit_spreads_to_the_sibling_profile():
    snapshot = _snapshot()

    changes = expand_profile_siblings(
        snapshot, plan_approved_changes(snapshot, _proposal(ENTITY_TOP, REF_TOP))
    )

    assert _targets(changes) == [ENTITY_TOP, ENTITY_STD]
    assert all(change.new_value == 28 for change in changes)

    totals = recalculate_calculated_totals(
        snapshot,
        [
            {
                "target_kind": "entity",
                "target_id": change.target_id,
                "field_path": change.field_path,
            }
            for change in changes
        ],
    )
    assert {extra["target_id"] for extra in totals} == {ENTITY_TOP, ENTITY_STD}


def test_sibling_with_a_different_value_is_left_alone():
    snapshot = _snapshot(practical_std=30)

    changes = expand_profile_siblings(
        snapshot, plan_approved_changes(snapshot, _proposal(ENTITY_TOP, REF_TOP))
    )

    assert _targets(changes) == [ENTITY_TOP]


def test_another_discipline_is_not_touched():
    snapshot = _snapshot(name_std="Другая дисциплина")

    changes = expand_profile_siblings(
        snapshot, plan_approved_changes(snapshot, _proposal(ENTITY_TOP, REF_TOP))
    )

    assert _targets(changes) == [ENTITY_TOP]


def test_existing_change_for_the_sibling_is_not_duplicated():
    snapshot = _snapshot()
    both = plan_approved_changes(snapshot, _proposal(ENTITY_TOP, REF_TOP))
    both += plan_approved_changes(snapshot, _proposal(ENTITY_STD, REF_STD))

    changes = expand_profile_siblings(snapshot, both)

    assert sorted(_targets(changes)) == [ENTITY_TOP, ENTITY_STD]
