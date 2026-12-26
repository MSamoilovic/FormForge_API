from pydantic import BaseModel, Field

# Long enough for a detailed form description; the limit keeps one request
# from sending the provider (and the bill) an arbitrarily large prompt.
MAX_PROMPT_LENGTH = 4000


class PromptRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=MAX_PROMPT_LENGTH)
