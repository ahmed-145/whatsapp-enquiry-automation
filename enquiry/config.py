"""Agency configuration.

Everything a client would want to change lives in config/agency.json: the
areas they cover, their eight answers, their viewing slots, their reminder
offsets. Nothing in that file is a market fact; it is the agency's own copy.
"""
from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = REPO_ROOT / "config" / "agency.json"


class Config:
    def __init__(self, data: dict, path: Path | None = None):
        self.data = data
        self.path = path

    @classmethod
    def load(cls, path: str | Path | None = None) -> "Config":
        p = Path(path) if path else DEFAULT_CONFIG_PATH
        with open(p, encoding="utf-8") as fh:
            return cls(json.load(fh), p)

    # -- business ---------------------------------------------------------
    @property
    def business(self) -> dict:
        return self.data["business"]

    @property
    def agency_name(self) -> str:
        return self.business["name"]

    @property
    def handoff_name(self) -> str:
        return self.business.get("handoff_name", "the team")

    @property
    def handoff_phone(self) -> str:
        return self.business["handoff_phone"]

    def hours_text(self) -> str:
        h = self.business["hours"]
        return f"{h['open']}-{h['close']} Sat-Thu, {h['friday']} Fri"

    # -- inventory vocabulary --------------------------------------------
    @property
    def areas(self) -> list[dict]:
        return self.data["areas"]

    def area_names(self) -> list[str]:
        return [a["name"] for a in self.areas]

    def areas_text(self) -> str:
        names = self.area_names()
        return ", ".join(names[:-1]) + " and " + names[-1]

    # -- copy -------------------------------------------------------------
    @property
    def faqs(self) -> list[dict]:
        return self.data["faqs"]

    @property
    def menu(self) -> str:
        return self.data["menu"]

    def menu_text(self, name: str) -> str:
        return self.menu.format(name=name or "there", agency=self.agency_name)

    def missing_field_question(self, field: str) -> str:
        return self.data["missing_field_questions"][field].format(areas=self.areas_text())

    @property
    def viewing_slots(self) -> dict:
        return self.data["viewing_slots"]

    @property
    def reminder_offsets_hours(self) -> list[int]:
        return self.data["reminders"]["offsets_hours"]

    def reminder_text(self, area: str, when: str, offset_hours: int) -> str:
        texts = self.data["reminders"]["texts"]
        template = texts.get(str(offset_hours)) or texts["24"]
        return template.format(area=area, when=when)

    def escalation_text(self) -> str:
        return self.data["escalation"]["text"].format(
            handoff=self.handoff_name, hours=self.hours_text()
        )

    @property
    def max_clarifying_questions(self) -> int:
        return int(self.data["escalation"]["max_clarifying_questions"])
