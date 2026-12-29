"""Shared enums and metadata schemas."""

from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field


class DataQuality(str, Enum):
    """Explicit indicator of market data reliability and freshness."""

    REAL_TIME = "REAL_TIME"
    DELAYED = "DELAYED"
    HISTORICAL = "HISTORICAL"
    MANUAL = "MANUAL"
    UNAVAILABLE = "UNAVAILABLE"


class ExerciseStyle(str, Enum):
    """Option exercise style."""

    AMERICAN = "AMERICAN"
    EUROPEAN = "EUROPEAN"
    UNKNOWN = "UNKNOWN"


class OptionType(str, Enum):
    CALL = "CALL"
    PUT = "PUT"


class PreservationPreference(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class DataSourceMeta(BaseModel):
    """Metadata attached to market data and analytical outputs."""

    source: str = "none"
    quality: DataQuality = DataQuality.UNAVAILABLE
    updated_at: datetime | None = None
    is_simulated: bool = False
    disclaimer: str = ""
    warnings: list[str] = Field(default_factory=list)
