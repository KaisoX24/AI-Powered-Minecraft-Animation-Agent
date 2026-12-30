from pydantic import BaseModel,ConfigDict,Field

class Timeline(BaseModel):
    model_config=ConfigDict(extra='allow')

    id:str
    type:str
    temp:str|None=None
    parent:str
    part_of:str|None=None
    model_part_name:str|None=None
    keyframes:dict[int,dict]=Field(default_factory=dict)

class Project(BaseModel):
    model_config = ConfigDict(extra="allow")

    format: int
    created_in: str
    templates: list[dict] = Field(default_factory=list)
    timelines: list[Timeline] = Field(default_factory=list)
    resources: list[dict] = Field(default_factory=list)

if __name__ == "__main__":
    import json
    import sys

    with open(sys.argv[1], encoding="utf-8-sig") as f:
        data = json.load(f)

    print(data)