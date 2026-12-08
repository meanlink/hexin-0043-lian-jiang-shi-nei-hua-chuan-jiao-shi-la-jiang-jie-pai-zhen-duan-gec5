from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, model_validator

Ref = Annotated[str, Field(min_length=3, max_length=28, pattern=r"^[A-Z0-9]+(?:-[A-Z0-9]+)*$")]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=160)]


class SegmentIn(BaseModel):
    reference: Ref
    crew_code: Ref
    sample_count: int = Field(ge=12, le=80)


class SampleIn(BaseModel):
    tick: int = Field(ge=0, le=79)
    load_value: int = Field(ge=0, le=120)
    slide_value: int = Field(ge=0, le=100)


class TicksIn(BaseModel):
    samples: list[SampleIn] = Field(min_length=1, max_length=80)

    @model_validator(mode="after")
    def distinct_ticks(self):
        if len({row.tick for row in self.samples}) != len(self.samples):
            raise ValueError("Tick offsets must be unique within the batch")
        return self


class CardIn(BaseModel):
    start_tick: int = Field(ge=0, le=79)
    coach_ref: Ref


class AcceptIn(BaseModel):
    note: Note
