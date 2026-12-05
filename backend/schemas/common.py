from typing import Annotated

from pydantic import StringConstraints

# Reusable, trimmed string types for request bodies.
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=20_000)]
