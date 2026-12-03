"""Parameter provenance (spec section 13).

Every scientific parameter carries a value (or explicit null), unit,
classification, source and uncertainty. An unresolved parameter is
``None`` -- never zero -- and using it must fail unless the run explicitly
switches to a labeled assumed scenario.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, field_validator

from vtrim.core.units import si_unit, to_si


class Classification(StrEnum):
    LITERATURE = "literature"
    MEASURED = "measured"
    DERIVED = "derived"
    FITTED = "fitted"
    ASSUMED = "assumed"
    DESIGN_TARGET = "design_target"
    UNRESOLVED = "unresolved"


class UnresolvedParameterError(RuntimeError):
    """Raised when an unresolved parameter is used without an assumed scenario."""


class Parameter(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    parameter_id: str
    value: float | None = None
    unit: str
    classification: Classification
    source: str | None = None
    uncertainty: float | None = None
    applicability: str | None = None

    @field_validator("unit")
    @classmethod
    def _known_unit(cls, v: str) -> str:
        si_unit(v)  # raises UnitError on unknown unit
        return v

    def si(self, *, allow_assumed: bool = False) -> float:
        """Return the SI value, refusing unresolved (and, unless allowed, assumed) values."""
        if self.value is None or self.classification is Classification.UNRESOLVED:
            raise UnresolvedParameterError(
                f"{self.parameter_id} is unresolved; supply a sourced value or an "
                "explicitly labeled assumed scenario"
            )
        if self.classification is Classification.ASSUMED and not allow_assumed:
            raise UnresolvedParameterError(
                f"{self.parameter_id} is an assumed value; pass allow_assumed=True "
                "and label the run as an assumed scenario"
            )
        return to_si(self.value, self.unit)
