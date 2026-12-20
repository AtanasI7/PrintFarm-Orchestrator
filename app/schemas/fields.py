"""Field types with rules that several schemas share."""

from typing import Annotated

from pydantic import Field, StringConstraints

MAX_INT = 2_147_483_647  # the largest number an INTEGER column in PostgreSQL can hold

# Same maximum lengths as the columns in app/models.
Str100 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Str255 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]

PositiveInt = Annotated[int, Field(gt=0, le=MAX_INT)]
NonNegativeInt = Annotated[int, Field(ge=0, le=MAX_INT)]
