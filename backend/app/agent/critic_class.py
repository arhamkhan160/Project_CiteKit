from typing import List

from pydantic import BaseModel


class PaperGrade(BaseModel):
    paper: int  # number of the paper in the prompt
    grade: int  # 0-3, see the critic prompt
    reason: str = ""


class CriticResponse(BaseModel):
    papers: List[PaperGrade]
