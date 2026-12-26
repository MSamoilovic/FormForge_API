"""
Service for importing forms from Excel files.

Supports:
- Generating the Excel template
- Parsing and validating Excel files
- Converting to a FormDefinition
"""

import zipfile
from io import BytesIO

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.domain.form_definition import FieldOption, FieldType, FormDefinition, FormField

# Allowed field types
ALLOWED_FIELD_TYPES = {
    "text": FieldType.TEXT,
    "email": FieldType.EMAIL,
    "number": FieldType.NUMBER,
    "textarea": FieldType.TEXT_AREA,
    "textArea": FieldType.TEXT_AREA,
    "select": FieldType.SELECT,
    "radio": FieldType.RADIO,
    "checkbox": FieldType.CHECKBOX,
    "date": FieldType.DATE,
}

# Types that require options
TYPES_REQUIRING_OPTIONS = {"select", "radio"}

# Limits for untrusted uploads. An .xlsx is a zip: a small upload can unpack
# into far more XML than openpyxl should parse (a "zip bomb"). zipfile never
# yields more than an entry's declared size, so checking the declared sizes
# bounds what openpyxl reads. A real form template unpacks to a few dozen KB.
MAX_UNPACKED_BYTES = 20 * 1024 * 1024
MAX_FIELDS = 200

# Excel styling
HEADER_FILL = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True)
HEADER_ALIGNMENT = Alignment(horizontal="center", vertical="center")
THIN_BORDER = Border(
    left=Side(style="thin"),
    right=Side(style="thin"),
    top=Side(style="thin"),
    bottom=Side(style="thin"),
)


class ExcelImportService:
    """Service for Excel import operations."""

    # --- Template Generation ---

    def generate_template(self) -> BytesIO:
        """
        Generate an empty Excel template for form import.

        Returns:
            BytesIO: The Excel file as a byte stream
        """
        wb = Workbook()

        # === Sheet 1: Form ===
        ws_form = wb.active
        ws_form.title = "Form"

        form_headers = ["name", "description"]
        form_example = ["My Form", "Form description (optional)"]

        self._write_header_row(ws_form, form_headers)
        self._write_data_row(ws_form, 2, form_example)
        self._auto_column_width(ws_form, form_headers)

        # === Sheet 2: Fields ===
        ws_fields = wb.create_sheet("Fields")

        field_headers = [
            "id",
            "label",
            "type",
            "placeholder",
            "required",
            "options",
            "min",
            "max",
        ]
        field_examples = [
            ["name", "Full Name", "text", "Enter your name...", "TRUE", "", "", ""],
            ["email", "Email Address", "email", "you@email.com", "TRUE", "", "", ""],
            ["age", "Age", "number", "", "FALSE", "", "18", "99"],
            [
                "country",
                "Country",
                "select",
                "Select a country",
                "TRUE",
                "Serbia, Croatia, Bosnia and Herzegovina",
                "",
                "",
            ],
            ["gender", "Gender", "radio", "", "FALSE", "Male, Female, Other", "", ""],
            [
                "newsletter",
                "Subscribe to newsletter",
                "checkbox",
                "",
                "FALSE",
                "",
                "",
                "",
            ],
            ["birth_date", "Date of birth", "date", "", "FALSE", "", "", ""],
            [
                "message",
                "Message",
                "textarea",
                "Enter your message...",
                "FALSE",
                "",
                "",
                "",
            ],
        ]

        self._write_header_row(ws_fields, field_headers)
        for i, row in enumerate(field_examples, start=2):
            self._write_data_row(ws_fields, i, row)
        self._auto_column_width(ws_fields, field_headers)

        # === Sheet 3: Instructions ===
        ws_help = wb.create_sheet("Instructions")
        instructions = [
            ["FormForge - Excel Import Template"],
            [""],
            ["SHEET: Form"],
            ["- name: Form name (required)"],
            ["- description: Form description (optional)"],
            [""],
            ["SHEET: Fields"],
            ["- id: Unique field ID (required, no spaces)"],
            ["- label: Label shown to the user (required)"],
            ["- type: Field type (required)"],
            [
                "  Allowed types: text, email, number, textarea, select, radio, checkbox, date"
            ],
            ["- placeholder: Placeholder text (optional)"],
            ["- required: TRUE or FALSE (optional, default: FALSE)"],
            [
                "- options: For select/radio - comma-separated options (required for select/radio)"
            ],
            ["- min: Minimum value for number fields (required for number)"],
            ["- max: Maximum value for number fields (required for number)"],
            [""],
            ["NOTES:"],
            ["- Do not rename the sheets (Form, Fields)"],
            ["- Do not change the header rows"],
            ["- You can delete the example rows and add your own"],
            ["- Field IDs must be unique"],
        ]

        for i, row in enumerate(instructions, start=1):
            ws_help.cell(row=i, column=1, value=row[0])
            if i == 1:
                ws_help.cell(row=i, column=1).font = Font(bold=True, size=14)

        ws_help.column_dimensions["A"].width = 80

        # Save to BytesIO
        output = BytesIO()
        wb.save(output)
        output.seek(0)

        return output

    # --- Excel Parsing & Validation ---

    def parse_excel(
        self, file_content: bytes
    ) -> tuple[bool, FormDefinition | None, list[str]]:
        """
        Parse an Excel file and return a FormDefinition or a list of errors.

        Args:
            file_content: Contents of the Excel file as bytes

        Returns:
            Tuple[bool, Optional[FormDefinition], List[str]]:
                - success: Whether parsing succeeded
                - form: FormDefinition on success, None otherwise
                - errors: List of errors (empty on success)
        """
        errors = []

        unpacked = _declared_unpacked_size(file_content)
        if unpacked is not None and unpacked > MAX_UNPACKED_BYTES:
            return (
                False,
                None,
                [
                    "Excel file is too large: it unpacks to more than "
                    f"{MAX_UNPACKED_BYTES // (1024 * 1024)} MB"
                ],
            )

        try:
            wb = load_workbook(filename=BytesIO(file_content), data_only=True)
        # openpyxl raises many unrelated types for a broken upload (BadZipFile,
        # InvalidFileException, KeyError, ValueError, ...): all mean "not a
        # readable .xlsx", which the caller reports as a 400.
        except Exception as e:  # noqa: BLE001
            return False, None, [f"Invalid Excel file: {e!s}"]

        # === Sheet validation ===
        if "Form" not in wb.sheetnames:
            errors.append("Missing required sheet: 'Form'")
        if "Fields" not in wb.sheetnames:
            errors.append("Missing required sheet: 'Fields'")

        if errors:
            return False, None, errors

        # === Parse the Form sheet ===
        ws_form = wb["Form"]
        form_data, form_errors = self._parse_form_sheet(ws_form)
        errors.extend(form_errors)

        # === Parse the Fields sheet ===
        ws_fields = wb["Fields"]
        fields, field_errors = self._parse_fields_sheet(ws_fields)
        errors.extend(field_errors)

        if errors:
            return False, None, errors

        # === Build the FormDefinition ===
        form_schema = FormDefinition(
            name=form_data["name"],
            description=form_data.get("description"),
            fields=fields,
            rules=None,
            theme=None,
        )

        return True, form_schema, []

    def _parse_form_sheet(self, ws) -> tuple[dict, list[str]]:
        """Parse the Form sheet."""
        errors = []
        form_data = {}

        # Expected headers
        headers = self._get_row_values(ws, 1)

        # Map headers to column indexes (case-insensitive). str(): a header
        # cell may hold a number or a date, not only text.
        header_map = {str(h).lower().strip(): i for i, h in enumerate(headers) if h}
        if "name" not in header_map:
            errors.append("Form sheet: Missing 'name' column")
            return form_data, errors

        # Read data from row 2
        values = self._get_row_values(ws, 2)

        if not values or len(values) == 0:
            errors.append("Form sheet: No data found in row 2")
            return form_data, errors

        # Name
        name_idx = header_map.get("name")
        if name_idx is not None and name_idx < len(values):
            name = values[name_idx]
            if name and str(name).strip():
                form_data["name"] = str(name).strip()
            else:
                errors.append("Form name is required")
        else:
            errors.append("Form name is required")

        # Description (optional)
        desc_idx = header_map.get("description")
        if desc_idx is not None and desc_idx < len(values):
            desc = values[desc_idx]
            if desc and str(desc).strip():
                form_data["description"] = str(desc).strip()

        return form_data, errors

    def _parse_fields_sheet(self, ws) -> tuple[list[FormField], list[str]]:
        """Parse the Fields sheet."""
        errors = []
        fields = []
        seen_ids = set()

        # Expected headers
        headers = self._get_row_values(ws, 1)

        if not headers:
            errors.append("Fields sheet: No headers found")
            return fields, errors

        # Map headers to column indexes (case-insensitive)
        header_map = {str(h).lower().strip(): i for i, h in enumerate(headers) if h}

        # Check required columns
        required_columns = ["id", "label", "type"]
        for col in required_columns:
            if col not in header_map:
                errors.append(f"Fields sheet: Missing required column '{col}'")

        if errors:
            return fields, errors

        # Parse rows (starting at row 2)
        row_num = 2
        while True:
            values = self._get_row_values(ws, row_num)

            # Stop at the first empty row
            if not values or all(v is None or str(v).strip() == "" for v in values):
                break

            if row_num - 1 > MAX_FIELDS:
                errors.append(f"Too many fields: at most {MAX_FIELDS} are allowed")
                break

            field, field_errors = self._parse_field_row(
                values, header_map, row_num, seen_ids
            )

            if field_errors:
                errors.extend(field_errors)
            elif field:
                fields.append(field)
                seen_ids.add(field.id)

            row_num += 1

        # Make sure there is at least one field
        if not fields and not errors:
            errors.append("At least one field is required")

        return fields, errors

    def _parse_field_row(
        self, values: list, header_map: dict, row_num: int, seen_ids: set
    ) -> tuple[FormField | None, list[str]]:
        """Parse a single row of the Fields sheet."""
        errors = []

        def get_value(column: str) -> str | None:
            idx = header_map.get(column)
            if idx is not None and idx < len(values):
                val = values[idx]
                if val is not None:
                    return str(val).strip()
            return None

        # === ID ===
        field_id = get_value("id")
        if not field_id:
            errors.append(f"Row {row_num}: Field ID is required")
            return None, errors

        # Validate ID format (no spaces; alphanumerics and _ only)
        if not field_id.replace("_", "").isalnum():
            errors.append(
                f"Row {row_num}: Field ID '{field_id}' contains invalid characters (use only letters, numbers, underscore)"
            )

        # Duplicate check
        if field_id in seen_ids:
            errors.append(f"Row {row_num}: Duplicate field ID: '{field_id}'")
            return None, errors

        # === Label ===
        label = get_value("label")
        if not label:
            errors.append(f"Row {row_num}: Field label is required")
            return None, errors

        # === Type ===
        field_type_str = get_value("type")
        if not field_type_str:
            errors.append(f"Row {row_num}: Field type is required")
            return None, errors

        field_type_str = field_type_str.lower()
        if field_type_str not in ALLOWED_FIELD_TYPES:
            allowed = ", ".join(ALLOWED_FIELD_TYPES.keys())
            errors.append(
                f"Row {row_num}: Invalid field type '{field_type_str}'. Allowed: {allowed}"
            )
            return None, errors

        field_type = ALLOWED_FIELD_TYPES[field_type_str]

        # === Placeholder ===
        placeholder = get_value("placeholder")

        # === Required ===
        required_str = get_value("required")
        required = False
        if required_str:
            required = required_str.upper() in ("TRUE", "YES", "1", "DA")

        # === Options (for select/radio) ===
        options_str = get_value("options")
        options = []

        if field_type_str in TYPES_REQUIRING_OPTIONS:
            if not options_str:
                errors.append(
                    f"Row {row_num}: Field '{field_id}' of type '{field_type_str}' requires options"
                )
            else:
                options = self._parse_options(options_str)
                if not options:
                    errors.append(
                        f"Row {row_num}: Field '{field_id}' has invalid options format"
                    )
        elif options_str:
            # Options on a non-select/radio field are still parsed (e.g. for checkbox)
            options = self._parse_options(options_str)

        # === Min/Max (for number) ===
        min_val = get_value("min")
        max_val = get_value("max")
        validations = []

        if field_type_str == "number":
            if not min_val:
                errors.append(
                    f"Row {row_num}: Field '{field_id}' of type 'number' requires 'min' value"
                )
            if not max_val:
                errors.append(
                    f"Row {row_num}: Field '{field_id}' of type 'number' requires 'max' value"
                )

            if min_val and max_val:
                try:
                    min_num = float(min_val)
                    max_num = float(max_val)

                    if min_num > max_num:
                        errors.append(
                            f"Row {row_num}: Field '{field_id}' has min ({min_val}) greater than max ({max_val})"
                        )
                    else:
                        validations.append({"type": "min", "value": min_num})
                        validations.append({"type": "max", "value": max_num})
                except ValueError:
                    errors.append(
                        f"Row {row_num}: Field '{field_id}' has invalid min/max values (must be numbers)"
                    )

        # Required validation
        if required:
            validations.append({"type": "required", "value": True})

        if errors:
            return None, errors

        # Build the FormField
        field = FormField(
            id=field_id,
            type=field_type,
            label=label,
            placeholder=placeholder,
            options=options if options else [],
            validations=validations,
            rules=[],
        )

        return field, []

    @staticmethod
    def _parse_options(options_str: str) -> list[FieldOption]:
        """Parse an options string into a list of FieldOption."""
        options = []
        parts = options_str.split(",")

        for part in parts:
            part = part.strip()
            if part:
                options.append(FieldOption(label=part, value=part))

        return options

    # --- Helper Methods ---

    @staticmethod
    def _write_header_row(ws, headers: list[str]):
        """Write a styled header row."""
        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
            cell.alignment = HEADER_ALIGNMENT
            cell.border = THIN_BORDER

    @staticmethod
    def _write_data_row(ws, row: int, values: list):
        """Write a data row."""
        for col, value in enumerate(values, start=1):
            cell = ws.cell(row=row, column=col, value=value)
            cell.border = THIN_BORDER

    @staticmethod
    def _auto_column_width(ws, headers: list[str]):
        """Auto-size column widths."""
        for i, header in enumerate(headers, start=1):
            col_letter = get_column_letter(i)
            ws.column_dimensions[col_letter].width = max(15, len(header) + 5)

    @staticmethod
    def _get_row_values(ws, row: int) -> list:
        """Return the cell values of a row."""
        values = []
        for cell in ws[row]:
            values.append(cell.value)
        return values


def _declared_unpacked_size(file_content: bytes) -> int | None:
    """Total size the zip entries declare once unpacked, or None if the
    content isn't a zip (load_workbook then reports it as invalid)."""
    try:
        with zipfile.ZipFile(BytesIO(file_content)) as archive:
            return sum(info.file_size for info in archive.infolist())
    except zipfile.BadZipFile:
        return None
