"""Visual theme of a form or of a single field."""

from pydantic import BaseModel, ConfigDict


class ThemeSettings(BaseModel):
    primaryColor: str | None = None
    backgroundColor: str | None = None
    textColor: str | None = None
    fontFamily: str | None = None
    borderRadius: int | None = None

    model_config = ConfigDict(from_attributes=True)
