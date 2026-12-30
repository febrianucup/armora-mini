from pydantic import BaseModel, ConfigDict, Field


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    session_id: str | None = None


class Source(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    key: str = Field(alias="_key")
    title: str = ""
    source_url: str | None = None


class Step(BaseModel):
    tool: str
    args: dict
    result_count: int

class AskResponse(BaseModel):
    answer: str
    sources: list[Source] = []
    steps: list[Step] = []