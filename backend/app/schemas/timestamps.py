from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator

from app.core.clock import as_utc_naive

# Both databases store naive UTC timestamps. Only offset-aware input needs conversion.
UtcTimestampInput = Annotated[datetime, AfterValidator(as_utc_naive)]
