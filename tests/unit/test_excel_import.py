"""ExcelImportService: parsing an uploaded workbook into a FormDefinition."""

from io import BytesIO
from typing import Any

import pytest
from openpyxl import Workbook

from app.application.forms import excel_import
from app.application.forms.excel_import import ExcelImportService
from app.domain.form_definition import FieldType

FIELD_HEADERS = [
    "id",
    "label",
    "type",
    "placeholder",
    "required",
    "options",
    "min",
    "max",
]


def _workbook(
    *,
    form: list[list[Any]] | None = None,
    fields: list[list[Any]] | None = None,
    field_headers: list[str] = FIELD_HEADERS,
    sheets: tuple[str, ...] = ("Form", "Fields"),
) -> bytes:
    """An .xlsx with a Form sheet (header row + values) and a Fields sheet.

    `fields` rows follow `field_headers`; shorter rows leave the rest empty.
    """
    wb = Workbook()
    wb.remove(wb.active)
    if "Form" in sheets:
        ws = wb.create_sheet("Form")
        for row in (
            form if form is not None else [["name", "description"], ["Survey", "About"]]
        ):
            ws.append(row)
    if "Fields" in sheets:
        ws = wb.create_sheet("Fields")
        ws.append(field_headers)
        for row in fields if fields is not None else [["q", "Question", "text"]]:
            ws.append(row)
    if not wb.sheetnames:
        wb.create_sheet("Other")
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def _parse(content: bytes):
    return ExcelImportService().parse_excel(content)


def _errors(content: bytes) -> list[str]:
    success, form, errors = _parse(content)
    assert success is False
    assert form is None
    return errors


# --- Success ---


def test_generated_template_parses_back():
    content = ExcelImportService().generate_template().getvalue()
    success, form, errors = _parse(content)
    assert (success, errors) == (True, [])
    assert form.name
    assert form.fields


def test_parses_form_and_fields():
    content = _workbook(
        fields=[
            ["full_name", "Full name", "text", "Your name", "yes"],
            ["age", "Age", "number", None, "no", None, 0, 120],
            ["color", "Color", "select", None, None, "red, green,, blue"],
            ["notes", "Notes", "textarea"],
            ["agree", "I agree", "checkbox", None, "TRUE", "yes"],
        ]
    )

    success, form, errors = _parse(content)

    assert (success, errors) == (True, [])
    assert form.name == "Survey"
    assert form.description == "About"
    by_id = {f.id: f for f in form.fields}
    assert list(by_id) == ["full_name", "age", "color", "notes", "agree"]

    assert by_id["full_name"].placeholder == "Your name"
    assert {"type": "required", "value": True} in by_id["full_name"].validations

    assert by_id["age"].type == FieldType.NUMBER
    assert by_id["age"].validations == [
        {"type": "min", "value": 0.0},
        {"type": "max", "value": 120.0},
    ]

    # Empty parts between commas are skipped; label and value are the same.
    assert [(o.label, o.value) for o in by_id["color"].options] == [
        ("red", "red"),
        ("green", "green"),
        ("blue", "blue"),
    ]
    assert by_id["notes"].type == FieldType.TEXT_AREA
    # Options are kept for other types too.
    assert [o.value for o in by_id["agree"].options] == ["yes"]


@pytest.mark.parametrize("value", ["TRUE", "yes", "1", "da", "Da"])
def test_required_accepts_several_spellings(value: str):
    _, form, _ = _parse(_workbook(fields=[["q", "Q", "text", None, value]]))
    assert {"type": "required", "value": True} in form.fields[0].validations


def test_required_defaults_to_false():
    _, form, _ = _parse(_workbook(fields=[["q", "Q", "text", None, "maybe"]]))
    assert form.fields[0].validations == []


def test_headers_and_types_are_case_insensitive():
    content = _workbook(
        form=[["Name"], ["Survey"]],
        field_headers=["ID", " Label ", "Type"],
        fields=[["q", "Q", "EMAIL"]],
    )
    success, form, _ = _parse(content)
    assert success is True
    assert form.fields[0].type == FieldType.EMAIL


def test_description_is_optional_and_name_is_trimmed():
    _, form, _ = _parse(_workbook(form=[["name", "description"], ["  Survey  ", "  "]]))
    assert form.name == "Survey"
    assert form.description is None


def test_parsing_stops_at_the_first_empty_row():
    content = _workbook(
        fields=[["a", "A", "text"], [None, None, None], ["b", "B", "text"]]
    )
    _, form, _ = _parse(content)
    assert [f.id for f in form.fields] == ["a"]


# --- File and sheet errors ---


def test_not_an_excel_file():
    errors = _errors(b"definitely not a zip")
    assert len(errors) == 1
    assert errors[0].startswith("Invalid Excel file")


def test_missing_both_sheets():
    assert _errors(_workbook(sheets=())) == [
        "Missing required sheet: 'Form'",
        "Missing required sheet: 'Fields'",
    ]


def test_missing_fields_sheet():
    assert _errors(_workbook(sheets=("Form",))) == ["Missing required sheet: 'Fields'"]


# --- Form sheet errors ---


def test_form_sheet_without_name_column():
    assert "Form sheet: Missing 'name' column" in _errors(
        _workbook(form=[["description"], ["About"]])
    )


@pytest.mark.parametrize(
    "rows", [[["name"]], [["name"], ["   "]]], ids=["no-row", "blank"]
)
def test_form_name_is_required(rows: list[list[Any]]):
    assert "Form name is required" in _errors(_workbook(form=rows))


def test_form_and_field_errors_are_reported_together():
    errors = _errors(_workbook(form=[["name"], [None]], fields=[["q", "Q", "nope"]]))
    assert errors[0] == "Form name is required"
    assert errors[1].startswith("Row 2: Invalid field type 'nope'")


# --- Fields sheet errors ---


def test_empty_fields_sheet_reports_the_missing_columns():
    # openpyxl returns one empty cell for an empty row, so an empty sheet
    # shows up as missing columns (the "No headers found" branch is unreachable).
    wb = Workbook()
    wb.active.title = "Form"
    wb.active.append(["name"])
    wb.active.append(["Survey"])
    wb.create_sheet("Fields")
    buffer = BytesIO()
    wb.save(buffer)
    assert _errors(buffer.getvalue()) == [
        "Fields sheet: Missing required column 'id'",
        "Fields sheet: Missing required column 'label'",
        "Fields sheet: Missing required column 'type'",
    ]


def test_fields_sheet_missing_required_columns():
    errors = _errors(_workbook(field_headers=["id", "placeholder"], fields=[]))
    assert errors == [
        "Fields sheet: Missing required column 'label'",
        "Fields sheet: Missing required column 'type'",
    ]


def test_at_least_one_field_is_required():
    assert _errors(_workbook(fields=[])) == ["At least one field is required"]


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ([None, "Q", "text", "placeholder"], "Row 2: Field ID is required"),
        (["q", None, "text"], "Row 2: Field label is required"),
        (["q", "Q", None, "placeholder"], "Row 2: Field type is required"),
        (["q", "Q", "slider"], "Row 2: Invalid field type 'slider'. Allowed: "),
        (["my id", "Q", "text"], "Row 2: Field ID 'my id' contains invalid characters"),
        (["q", "Q", "select"], "Row 2: Field 'q' of type 'select' requires options"),
        (
            ["q", "Q", "radio", None, None, " , ,"],
            "Row 2: Field 'q' has invalid options format",
        ),
        (["n", "N", "number", None, None, None, None, 5], "requires 'min' value"),
        (["n", "N", "number", None, None, None, 1], "requires 'max' value"),
        (
            ["n", "N", "number", None, None, None, 9, 1],
            "has min (9) greater than max (1)",
        ),
        (
            ["n", "N", "number", None, None, None, "low", "high"],
            "invalid min/max values",
        ),
    ],
    ids=[
        "no-id",
        "no-label",
        "no-type",
        "unknown-type",
        "bad-id",
        "select-without-options",
        "empty-options",
        "number-without-min",
        "number-without-max",
        "min-above-max",
        "non-numeric-min-max",
    ],
)
def test_invalid_field_row(row: list[Any], message: str):
    errors = _errors(_workbook(fields=[row]))
    assert any(message in e for e in errors), errors


def test_duplicate_field_id():
    errors = _errors(_workbook(fields=[["q", "A", "text"], ["q", "B", "text"]]))
    assert errors == ["Row 3: Duplicate field ID: 'q'"]


def test_all_row_errors_are_collected():
    errors = _errors(
        _workbook(
            fields=[["ok", "OK", "text"], ["a", "A", "select"], ["b", None, "text"]]
        )
    )
    assert errors == [
        "Row 3: Field 'a' of type 'select' requires options",
        "Row 4: Field label is required",
    ]


# --- Untrusted uploads ---


def test_a_number_in_the_form_header_row_is_not_a_crash():
    # Before: AttributeError (header.lower() on an int), a 500.
    success, form, errors = _parse(_workbook(form=[["name", 2024], ["Survey", "x"]]))
    assert (success, errors) == (True, [])
    assert form.name == "Survey"


def test_a_file_that_unpacks_too_large_is_refused(monkeypatch):
    monkeypatch.setattr(excel_import, "MAX_UNPACKED_BYTES", 1000)
    (error,) = _errors(_workbook())
    assert error.startswith("Excel file is too large")


def test_too_many_fields(monkeypatch):
    monkeypatch.setattr(excel_import, "MAX_FIELDS", 2)
    rows = [[f"f{i}", f"Field {i}", "text"] for i in range(3)]
    assert _errors(_workbook(fields=rows)) == ["Too many fields: at most 2 are allowed"]
    success, form, _ = _parse(_workbook(fields=rows[:2]))
    assert success and len(form.fields) == 2
