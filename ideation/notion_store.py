from notion_client import Client
from ideation.config import get_settings
from ideation.models import Idea, Stage, Scores
from datetime import datetime


def _client() -> Client:
    return Client(auth=get_settings().notion_api_key)


def _db_id() -> str:
    return get_settings().notion_database_id


def _rich_text(value: str) -> list[dict]:
    """Create a Notion rich_text property value."""
    if not value:
        return []
    # Notion limits rich_text blocks to 2000 chars each
    blocks = []
    for i in range(0, len(value), 2000):
        blocks.append({"type": "text", "text": {"content": value[i:i + 2000]}})
    return blocks


def _extract_text(prop: dict) -> str:
    """Extract plain text from a Notion rich_text or title property."""
    items = prop.get("rich_text", prop.get("title", []))
    return "".join(item.get("plain_text", "") for item in items)


def _extract_number(prop: dict) -> int | None:
    """Extract number from a Notion number property."""
    return prop.get("number")


def _extract_select(prop: dict) -> str:
    """Extract value from a Notion select property."""
    sel = prop.get("select")
    if sel:
        return sel.get("name", "")
    return ""


def idea_to_properties(idea: Idea) -> dict:
    """Convert an Idea model to Notion page properties."""
    props = {
        "Name": {"title": _rich_text(idea.title)},
        "Description": {"rich_text": _rich_text(idea.description)},
        "Stage": {"select": {"name": idea.stage.value}},
        "Problem Statement": {"rich_text": _rich_text(idea.problem_statement)},
        "Target Audience": {"rich_text": _rich_text(idea.target_audience)},
        "Key Assumptions": {"rich_text": _rich_text(idea.key_assumptions)},
        "Clarified Summary": {"rich_text": _rich_text(idea.clarified_summary)},
        "Score Rationale": {"rich_text": _rich_text(idea.score_rationale)},
        "Comparison Notes": {"rich_text": _rich_text(idea.comparison_notes)},
        "Action Plan": {"rich_text": _rich_text(idea.action_plan)},
        "Next Steps": {"rich_text": _rich_text(idea.next_steps)},
    }

    if idea.scores:
        props["Feasibility"] = {"number": idea.scores.feasibility}
        props["Impact"] = {"number": idea.scores.impact}
        props["Effort"] = {"number": idea.scores.effort}
        props["Excitement"] = {"number": idea.scores.excitement}
        props["Alignment"] = {"number": idea.scores.alignment}

    if idea.decision:
        props["Decision"] = {"select": {"name": idea.decision}}

    return props


def page_to_idea(page: dict) -> Idea:
    """Convert a Notion page to an Idea model."""
    props = page["properties"]

    scores = None
    feasibility = _extract_number(props.get("Feasibility", {}))
    if feasibility is not None:
        scores = Scores(
            feasibility=feasibility,
            impact=_extract_number(props.get("Impact", {})) or 1,
            effort=_extract_number(props.get("Effort", {})) or 1,
            excitement=_extract_number(props.get("Excitement", {})) or 1,
            alignment=_extract_number(props.get("Alignment", {})) or 1,
        )

    created_str = page.get("created_time", "")
    created_at = datetime.fromisoformat(created_str.replace("Z", "+00:00")) if created_str else datetime.now()

    return Idea(
        id=page["id"],
        title=_extract_text(props.get("Name", {})),
        description=_extract_text(props.get("Description", {})),
        stage=Stage(_extract_select(props.get("Stage", {})) or "Capture"),
        created_at=created_at,
        problem_statement=_extract_text(props.get("Problem Statement", {})),
        target_audience=_extract_text(props.get("Target Audience", {})),
        key_assumptions=_extract_text(props.get("Key Assumptions", {})),
        clarified_summary=_extract_text(props.get("Clarified Summary", {})),
        scores=scores,
        score_rationale=_extract_text(props.get("Score Rationale", {})),
        comparison_notes=_extract_text(props.get("Comparison Notes", {})),
        action_plan=_extract_text(props.get("Action Plan", {})),
        next_steps=_extract_text(props.get("Next Steps", {})),
        decision=_extract_select(props.get("Decision", {})),
    )


def create_idea(idea: Idea) -> str:
    """Create a new idea in Notion. Returns the page ID."""
    client = _client()
    page = client.pages.create(
        parent={"database_id": _db_id()},
        properties=idea_to_properties(idea),
    )
    return page["id"]


def update_idea(idea: Idea) -> None:
    """Update an existing idea in Notion."""
    if not idea.id:
        raise ValueError("Cannot update idea without an ID")
    client = _client()
    client.pages.update(page_id=idea.id, properties=idea_to_properties(idea))


def get_idea(page_id: str) -> Idea:
    """Fetch a single idea from Notion by page ID."""
    client = _client()
    page = client.pages.retrieve(page_id=page_id)
    return page_to_idea(page)


def list_ideas(stage: Stage | None = None) -> list[Idea]:
    """List all ideas, optionally filtered by stage."""
    client = _client()

    filter_params = {}
    if stage:
        filter_params["filter"] = {
            "property": "Stage",
            "select": {"equals": stage.value},
        }

    results = client.databases.query(database_id=_db_id(), **filter_params)
    return [page_to_idea(page) for page in results["results"]]


def get_top_ideas(n: int = 3) -> list[Idea]:
    """Get the top N ideas sorted by total score (descending)."""
    # Notion can't sort by formula easily, so we fetch scored ideas and sort locally
    scored = list_ideas(Stage.SCORE)
    scored.sort(key=lambda i: i.scores.total if i.scores else 0, reverse=True)
    return scored[:n]
