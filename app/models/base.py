"""Base class for models that travel to the browser."""

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class ApiModel(BaseModel):
    """Snake case in Python, camel case in JSON."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)
