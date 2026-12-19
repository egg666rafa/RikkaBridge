"""Input contracts shared by the API, demo bootstrap and workflow tests."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Space = Literal["demo", "personal"]
Area = Literal["MCP", "模型接口", "对话", "更新", "语音", "其他"]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=130)]
Message = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=3000)]


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    request_id: UUID


class Create(Command):
    topic: Short
    body: Message
    device: str = Field(default="", max_length=100)
    product_version: str = Field(default="", max_length=48)
    reporter: str = Field(default="匿名反馈", min_length=1, max_length=48)
    priority: Literal["urgent", "normal", "low"] = "normal"


class Change(Command):
    revision: int = Field(ge=1)


class Action(Change):
    action: Literal["claim", "ask", "respond", "escalate", "link", "unlink", "note", "classify"]
    category: Literal["bug", "enhancement"] | None = None
    review_id: int | None = Field(default=None, gt=0)
    message: str = Field(default="", max_length=3000)
    title: str = Field(default="", max_length=130)
    area: Area = "其他"
    defect_id: int | None = Field(default=None, gt=0)
    run_id: int | None = Field(default=None, gt=0)


class Customer(Change):
    action: Literal["supplement", "confirm", "reject", "reopen"]
    message: str = Field(default="", max_length=3000)
    device: str = Field(default="", max_length=100)
    product_version: str = Field(default="", max_length=48)


class Fix(Change):
    release: Short
    outcome: Message


class Analyze(Change):
    engine: Literal["local", "deepseek"] = "local"
    kind: Literal["diagnosis", "category"] = "diagnosis"
    allow_external: bool = False


class Draft(Change):
    area: Area
    title: Short
    content: Message
    applies: str = Field(default="", max_length=80)


class Review(Change):
    action: Literal["publish", "dispute", "restore", "revise"]
    note: Short
    target: int | None = Field(default=None, gt=0)
    title: str = Field(default="", max_length=130)
    content: str = Field(default="", max_length=3000)
    applies: str = Field(default="", max_length=80)
