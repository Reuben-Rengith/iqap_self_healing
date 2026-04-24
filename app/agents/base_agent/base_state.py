from pydantic import BaseModel
from typing import Dict


class OutputFormat(BaseModel):
    update: Dict
    goto: str
