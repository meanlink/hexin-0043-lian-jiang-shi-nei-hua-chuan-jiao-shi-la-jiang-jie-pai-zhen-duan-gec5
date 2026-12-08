from typing import Annotated, Optional

from pydantic import BaseModel, Field, StringConstraints, model_validator

Ref = Annotated[str, Field(min_length=3, max_length=28, pattern=r"^[A-Z0-9]+(?:-[A-Z0-9]+)*$")]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=160)]
BenchRef = Annotated[str, Field(min_length=3, max_length=28, pattern=r"^[A-Z0-9]+(?:-[A-Z0-9]+)*$")]

MAX_TICK = 159  # 新台架双密度：80 个标准刻 × 2 - 1
MAX_SAMPLES = 160


class SegmentIn(BaseModel):
    reference: Ref
    crew_code: Ref
    sample_count: int = Field(ge=12, le=MAX_SAMPLES)
    bench_code: BenchRef = "LEGACY-1"
    # 密度允许留空：留空段封段后只能阻断为 sampling_density_unknown，
    # 由 operator 补登记后从原段重试，期间不会产生任何结论或补练卡。
    sampling_density: Optional[int] = Field(default=None, ge=1, le=2)

    @model_validator(mode="after")
    def density_capacity(self):
        if self.sampling_density is not None and self.sample_count % self.sampling_density:
            raise ValueError("sample_count must divide evenly by the sampling density")
        return self


class SampleIn(BaseModel):
    tick: int = Field(ge=0, le=MAX_TICK)
    load_value: int = Field(ge=0, le=120)
    slide_value: int = Field(ge=0, le=100)


class TicksIn(BaseModel):
    samples: list[SampleIn] = Field(min_length=1, max_length=MAX_SAMPLES)

    @model_validator(mode="after")
    def distinct_ticks(self):
        if len({row.tick for row in self.samples}) != len(self.samples):
            raise ValueError("Tick offsets must be unique within the batch")
        return self


class DensityIn(BaseModel):
    sampling_density: int = Field(ge=1, le=2)


class CardIn(BaseModel):
    start_tick: int = Field(ge=0, le=MAX_TICK)
    coach_ref: Ref


class AcceptIn(BaseModel):
    note: Note
