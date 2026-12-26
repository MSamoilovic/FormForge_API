"""
Service for communicating with the AI model.

Uses an OpenAI-compatible interface, so the provider is a matter of
configuration (`AI_BASE_URL` / `AI_MODEL` / `AI_API_KEY`) rather than code.
Defaults to Gemini; a local Ollama works the same way, without a key.

Prompts live here, not in the routes: a route passes the user's text in and
gets a result (or an `AIServiceError`) back.
"""

import json
import logging

from openai import AsyncOpenAI
from pydantic import ValidationError

from app.application.errors import AIServiceError
from app.core.config import settings
from app.domain.form_definition import FormDefinition

logger = logging.getLogger(__name__)

# The OpenAI client refuses to start without a key, but local providers such
# as Ollama ignore it: this stands in when AI_API_KEY is not set.
NO_API_KEY = "not-set"

NO_RESPONSE = "Could not get a response from the AI model."
INVALID_JSON = "AI failed to generate valid JSON."
SCHEMA_MISMATCH = "AI response did not match the required form schema."


DUPLICATE_FIELD_IDS = "AI generated a form with duplicate field ids."

# A complete answer for one description, shown to the model as the expected
# shape. It must stay a valid FormDefinition (checked in the unit tests).
FORM_GENERATION_EXAMPLE_DESCRIPTION = (
    "Workshop registration: name, email, t-shirt size, whether they want "
    "lunch, and if so, any dietary restrictions."
)
FORM_GENERATION_EXAMPLE = {
    "name": "Workshop registration",
    "description": "Sign up for the workshop.",
    "submitMessage": "Thanks, you're registered!",
    "fields": [
        {
            "id": "full_name",
            "type": "text",
            "label": "Full name",
            "placeholder": "Jane Doe",
            "required": True,
            "validations": [
                {
                    "type": "maxLength",
                    "value": 100,
                    "message": "Use at most 100 characters.",
                }
            ],
        },
        {
            "id": "email",
            "type": "email",
            "label": "Email",
            "placeholder": "jane@example.com",
            "required": True,
        },
        {
            "id": "tshirt_size",
            "type": "select",
            "label": "T-shirt size",
            "options": [
                {"label": "Small", "value": "s"},
                {"label": "Medium", "value": "m"},
                {"label": "Large", "value": "l"},
            ],
        },
        {"id": "wants_lunch", "type": "checkbox", "label": "I want lunch"},
        {
            "id": "dietary_restrictions",
            "type": "textArea",
            "label": "Dietary restrictions",
            "placeholder": "e.g. vegetarian",
        },
    ],
    "rules": [
        {
            "id": "show_diet_when_lunch",
            "description": "Ask about diet only when lunch is wanted",
            "conditions": [
                {"fieldId": "wants_lunch", "operator": "equals", "value": True}
            ],
            "actions": [{"targetFieldId": "dietary_restrictions", "type": "show"}],
        }
    ],
}

# `FormField.validations` is `list[Any]` in the domain, so the JSON schema
# doesn't show its shape: the prompt spells out what the frontend's
# ValidationRule (libs/models/src/validation.model.ts) accepts.
_FORM_GENERATION_INSTRUCTIONS = """\
You are an expert assistant for creating web forms. Convert the user's \
description of a form into a single JSON object that conforms to the JSON \
schema below. Output only that object.

Fields:
- Every field has an 'id', a 'type' and a 'label'. Field ids are unique \
within the form, short, descriptive snake_case in English (e.g. \
'full_name', 'user_email').
- Pick the most specific type: 'email', 'url', 'phone', 'number', 'date', \
'textArea' for long text, and so on.
- 'select', 'radio', 'multiSelect' and 'likertScale' fields MUST have an \
'options' array; each option has a 'label' (shown to the user) and a \
'value' (stable, lowercase snake_case). Other types have no options.
- A field the user needs answered gets "required": true. Don't express \
"required" as a validation.
- Add a 'placeholder' where it helps. For 'number' fields, set 'min', \
'max' and 'step' when the description implies a range.

Validations (the schema doesn't show their shape):
- Each entry of 'validations' is {"type": ..., "value": ..., "message": ...}.
- 'type' is one of: 'minLength', 'maxLength', 'pattern', 'min', 'max'. \
'value' is a number, except for 'pattern', where it is a regular \
expression string. 'message' is the error text shown to the user.
- Add validations only when the description asks for a limit or a format. \
Don't add 'pattern' for emails, URLs or phone numbers: their field type \
already validates them.

Rules and theme:
- Add 'rules' only when the description contains conditional logic \
("if ..., then ask ..."). Every 'fieldId' and 'targetFieldId' must be the \
id of a field in this form. 'show' makes the target visible while the \
conditions hold and hidden otherwise.
- Leave out 'theme' unless the description asks for colors or fonts.

Language:
- Write 'name', 'description', 'submitMessage', labels, placeholders, \
option labels and validation messages in the same language as the user's \
message: an English message gets English texts, a Serbian message gets \
Serbian texts. Never translate them into any other language. Ids and \
option values are always English.

If the description is not about a form, still answer with the closest \
reasonable form.

JSON schema:
"""


def _form_generation_prompt() -> str:
    schema = json.dumps(FormDefinition.model_json_schema(), separators=(",", ":"))
    example = json.dumps(FORM_GENERATION_EXAMPLE, separators=(",", ":"))
    return (
        f"{_FORM_GENERATION_INSTRUCTIONS}{schema}\n\n"
        f"Example description: {FORM_GENERATION_EXAMPLE_DESCRIPTION}\n"
        f"Example answer: {example}\n"
    )


# Built once: the schema doesn't change while the process runs.
FORM_GENERATION_PROMPT = _form_generation_prompt()


class AIService:
    def __init__(self):
        self.client = AsyncOpenAI(
            base_url=settings.AI_BASE_URL,
            api_key=settings.AI_API_KEY or NO_API_KEY,
            # The client's own default is 10 minutes, retried twice: a stuck
            # provider would hold the request for half an hour.
            timeout=settings.AI_TIMEOUT_SECONDS,
            max_retries=1,
        )
        self.model = settings.AI_MODEL
        self.reasoning_effort = settings.AI_REASONING_EFFORT

    async def generate_response(self, prompt: str) -> str:
        """Free-form text response to a prompt."""
        return await self._complete([{"role": "user", "content": prompt}])

    async def generate_form(self, description: str) -> FormDefinition:
        """
        Turns a text description into a form definition.

        Raises `AIServiceError` when the model can't be reached or its answer
        is not valid JSON or doesn't fit `FormDefinition`.
        """
        raw = await self.generate_json_from_prompt(
            system_prompt=FORM_GENERATION_PROMPT, user_prompt=description
        )
        try:
            form = FormDefinition.model_validate(json.loads(raw))
        except json.JSONDecodeError as err:
            logger.error("AI returned invalid JSON: %s", raw)
            raise AIServiceError(INVALID_JSON) from err
        except ValidationError as err:
            logger.exception("AI JSON did not match schema")
            raise AIServiceError(SCHEMA_MISMATCH) from err

        # FormDefinition doesn't check this, and the frontend keys its form
        # controls by field id: a duplicate would silently replace a field.
        ids = [field.id for field in form.fields]
        duplicates = sorted({i for i in ids if ids.count(i) > 1})
        if duplicates:
            logger.error("AI returned duplicate field ids: %s", duplicates)
            raise AIServiceError(DUPLICATE_FIELD_IDS)
        return form

    async def generate_json_from_prompt(
        self, system_prompt: str, user_prompt: str
    ) -> str:
        """
        Returns the model's response in JSON format as a string.

        Does not parse or validate — that is the caller's responsibility,
        since the caller knows which schema it needs to fit.
        """
        return await self._complete(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            response_format={"type": "json_object"},
        )

    async def _complete(self, messages: list[dict[str, str]], **options) -> str:
        """One chat completion; any provider failure becomes an `AIServiceError`."""
        if self.reasoning_effort is not None:
            options["reasoning_effort"] = self.reasoning_effort
        try:
            response = await self.client.chat.completions.create(
                model=self.model, messages=messages, **options
            )
        except Exception as err:
            logger.exception("AI request failed")
            raise AIServiceError(NO_RESPONSE) from err

        # A provider may answer without a choice or with empty content (e.g.
        # a filtered answer): that is no response, not a crash.
        content = response.choices[0].message.content if response.choices else None
        if content is None:
            logger.error("AI response had no content: %r", response)
            raise AIServiceError(NO_RESPONSE)
        return content
