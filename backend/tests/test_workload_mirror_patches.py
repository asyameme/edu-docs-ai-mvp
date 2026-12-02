"""Правка вида нагрузки переносится на параллельные ячейки строки семестра."""

import json
from io import BytesIO
from zipfile import ZipFile

from test_generation_docx_patch import make_docx

from worker.generation import (
    FieldChange,
    FieldEvidence,
    OriginalDocument,
    SourceEvidence,
    build_generation_documents,
    read_area_text,
)

DOC = "6c6c0000-0000-4000-8000-000000000001"
REF = "6c6c0000-0000-4000-8000-000000000002"
ENTITY = "6c6c0000-0000-4000-8000-000000000003"
KIND = "/attributes/hours_by_kind/сам.раб. с использованием методических материалов"


def _table(*rows):
    body = "".join(
        "<w:tr>"
        + "".join(
            f"<w:tc><w:p><w:r><w:t>{cell}</w:t></w:r></w:p></w:tc>"
            for cell in row
        )
        + "</w:tr>"
        for row in rows
    )
    return f"<w:tbl>{body}</w:tbl>"


def _rpd_docx(itogo_sam="60"):
    """Таблица нагрузки: профиль, строка семестра, строка недель, ИТОГО."""

    return make_docx(
        _table(
            ("Период", "лекции", "практические", "сам.раб."),
            ("Профиль ТОП", "", "", ""),
            ("Семестр 5", "28", "28", "60"),
            ("", "5-25", "5-25", "1-1"),
            ("ИТОГО", "28", "38", itogo_sam),
            ("Профиль СТАНДАРТ", "", "", ""),
            ("Семестр 6", "28", "28", "60"),
            ("", "5-25", "5-25", "1-1"),
            ("ИТОГО", "28", "38", itogo_sam),
        )
    )


def _documents(docx, total_value=60):
    change = FieldChange("entity", ENTITY, KIND, 50)
    link = FieldEvidence("entity", ENTITY, KIND, REF, {"value": total_value})
    ref = SourceEvidence(REF, DOC, json.dumps({"table": 1, "row": 5, "col": 4}))
    return build_generation_documents(
        [change], [link], [ref], [OriginalDocument(DOC, "RPD", "РПД.docx", docx)]
    )


def test_workload_edit_spreads_to_semester_rows_of_both_profiles():
    from worker.generation import generate_docx_package

    documents = _documents(_rpd_docx())

    with ZipFile(BytesIO(generate_docx_package(documents))) as archive:
        result = archive.read("РПД.docx")

    # Свидетельство — ячейка ИТОГО первого профиля; зеркала — строки семестров
    # обоих профилей и ИТОГО второго профиля (тот же столбец, тот же текст).
    rows = [text for text in read_area_text(result, {"table": 1}) if text]
    assert rows.count("60") == 0
    assert rows.count("50") == 4
    # Практические 38 против 28 — осознанное расхождение строк, не трогаем.
    assert rows.count("38") == 2 and rows.count("28") >= 4


def test_differing_semester_value_is_not_touched():
    # ИТОГО сам.раб обоих профилей 66, строки семестров 60: совпадений с 66
    # кроме самих ИТОГО нет — заменяются только две ячейки ИТОГО.
    documents = _documents(_rpd_docx(itogo_sam="66"), total_value=66)

    assert [patch.source_ref.get("row") for patch in documents[0].patches] == [5, 9]
