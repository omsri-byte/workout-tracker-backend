from pydantic import BaseModel
from typing import List, Optional
from datetime import date


class ExerciseCreate(BaseModel):
    name: str
    sets: int
    reps: int
    weight: Optional[float] = None


class WorkoutCreate(BaseModel):
    date: date
    muscle_group: str
    notes: Optional[str] = None
    exercises: List[ExerciseCreate]

class ExerciseResponse(BaseModel):
    name: str
    sets: int
    reps: int
    weight: float | None

    class Config:
        from_attributes = True


class WorkoutResponse(BaseModel):
    id: int
    date: date
    day: str
    muscle_group: str
    notes: str | None
    exercises: list[ExerciseResponse]

    class Config:
        from_attributes = True
