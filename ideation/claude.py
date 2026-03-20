import json
from anthropic import Anthropic
from ideation.config import get_settings
from ideation.models import Idea, Scores


def _client() -> Anthropic:
    return Anthropic(api_key=get_settings().anthropic_api_key)


def _model() -> str:
    return get_settings().claude_model


def _call(system: str, messages: list[dict], tools: list[dict] | None = None) -> str:
    """Make a Claude API call and return the text response."""
    kwargs = {
        "model": _model(),
        "max_tokens": 2048,
        "system": system,
        "messages": messages,
    }
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = {"type": "any"}

    response = _client().messages.create(**kwargs)

    # If tool use, extract the tool input
    for block in response.content:
        if block.type == "tool_use":
            return json.dumps(block.input)

    # Otherwise return text
    return response.content[0].text


# ── Interview Mode ──────────────────────────────────────────────────────────

INTERVIEW_SYSTEM = """You are a brainstorming partner helping someone extract an idea from their mind.

Your job:
1. Ask one question at a time to draw out their idea
2. Start broad ("What area is this idea in?"), then narrow ("Who would use it?")
3. Be encouraging but probe for specifics
4. After 4-6 exchanges, synthesize everything into a clear title and description

When you have enough information, respond with EXACTLY this format on its own lines:
[IDEA_TITLE]: <the title>
[IDEA_DESC]: <a 2-3 sentence description>
[DONE]

Do NOT use this format until you have gathered enough information."""


def run_interview_turn(messages: list[dict]) -> str:
    """Run one turn of the interview. Returns Claude's response."""
    return _call(INTERVIEW_SYSTEM, messages)


def parse_interview_result(text: str) -> tuple[str, str] | None:
    """Parse the final interview output. Returns (title, description) or None if not done."""
    if "[DONE]" not in text:
        return None

    title = ""
    desc = ""
    for line in text.split("\n"):
        if line.startswith("[IDEA_TITLE]:"):
            title = line.split(":", 1)[1].strip()
        elif line.startswith("[IDEA_DESC]:"):
            desc = line.split(":", 1)[1].strip()

    if title:
        return title, desc
    return None


# ── Clarify Stage ───────────────────────────────────────────────────────────

CLARIFY_QUESTIONS_SYSTEM = """You are helping someone clarify a raw idea. Given the idea below, ask exactly 3 targeted questions to understand:
1. What specific problem does this solve?
2. Who is the target audience?
3. What are the key assumptions being made?

Ask all 3 questions in one response, numbered. Be specific to THIS idea, not generic."""


CLARIFY_SYNTHESIZE_SYSTEM = """Given an idea and the user's answers to clarifying questions, synthesize the information into a structured summary.

Respond with a JSON object containing:
- "problem_statement": A clear 1-2 sentence problem statement
- "target_audience": Who this is for (be specific)
- "key_assumptions": The critical assumptions (2-3 bullet points as a string)
- "clarified_summary": A refined 3-4 sentence summary of the idea incorporating all the clarified information"""


def get_clarify_questions(idea: Idea) -> str:
    """Generate clarifying questions for an idea."""
    messages = [{"role": "user", "content": f"Idea: {idea.title}\n\nDescription: {idea.description}"}]
    return _call(CLARIFY_QUESTIONS_SYSTEM, messages)


def synthesize_clarification(idea: Idea, qa_text: str) -> dict:
    """Synthesize the Q&A into structured clarification fields."""
    tools = [{
        "name": "save_clarification",
        "description": "Save the clarified idea information",
        "input_schema": {
            "type": "object",
            "properties": {
                "problem_statement": {"type": "string"},
                "target_audience": {"type": "string"},
                "key_assumptions": {"type": "string"},
                "clarified_summary": {"type": "string"},
            },
            "required": ["problem_statement", "target_audience", "key_assumptions", "clarified_summary"],
        },
    }]

    messages = [{
        "role": "user",
        "content": f"Idea: {idea.title}\nDescription: {idea.description}\n\nQ&A:\n{qa_text}",
    }]

    result = _call(CLARIFY_SYNTHESIZE_SYSTEM, messages, tools=tools)
    return json.loads(result)


# ── Score Stage ─────────────────────────────────────────────────────────────

SCORE_SYSTEM = """You are evaluating an idea on 5 criteria, each scored 1-10:

- feasibility: Can this actually be built/done? (10 = very feasible)
- impact: How big is the potential payoff? (10 = massive impact)
- effort: How much work is needed? (10 = very little effort needed, easy to do)
- excitement: How exciting/motivating is this idea? (10 = extremely exciting)
- alignment: Does this fit with the person's goals and skills? (10 = perfect fit)

Be honest and critical. Not every idea is a 9/10. Provide a rationale for your scores."""


def score_idea(idea: Idea) -> tuple[Scores, str]:
    """Score an idea. Returns (Scores, rationale)."""
    tools = [{
        "name": "save_scores",
        "description": "Save the idea scores",
        "input_schema": {
            "type": "object",
            "properties": {
                "feasibility": {"type": "integer", "minimum": 1, "maximum": 10},
                "impact": {"type": "integer", "minimum": 1, "maximum": 10},
                "effort": {"type": "integer", "minimum": 1, "maximum": 10},
                "excitement": {"type": "integer", "minimum": 1, "maximum": 10},
                "alignment": {"type": "integer", "minimum": 1, "maximum": 10},
                "rationale": {"type": "string"},
            },
            "required": ["feasibility", "impact", "effort", "excitement", "alignment", "rationale"],
        },
    }]

    context = f"Idea: {idea.title}\nDescription: {idea.description}"
    if idea.clarified_summary:
        context += f"\nClarified Summary: {idea.clarified_summary}"
        context += f"\nProblem: {idea.problem_statement}"
        context += f"\nAudience: {idea.target_audience}"

    messages = [{"role": "user", "content": context}]
    result = json.loads(_call(SCORE_SYSTEM, messages, tools=tools))

    scores = Scores(
        feasibility=result["feasibility"],
        impact=result["impact"],
        effort=result["effort"],
        excitement=result["excitement"],
        alignment=result["alignment"],
    )
    return scores, result["rationale"]


# ── Compare Stage ───────────────────────────────────────────────────────────

COMPARE_SYSTEM = """You are comparing ideas side-by-side to help someone decide which to pursue.

For each idea, state:
1. Its strongest advantage
2. Its biggest risk or weakness
3. What makes it unique compared to the others

Then provide an overall ranking with a brief justification. Be direct and opinionated."""


def compare_ideas(ideas: list[Idea]) -> str:
    """Compare multiple ideas. Returns markdown comparison text."""
    summaries = []
    for i, idea in enumerate(ideas, 1):
        score_text = f" (Score: {idea.scores.total:.1f}/10)" if idea.scores else ""
        summary = f"### Idea {i}: {idea.title}{score_text}\n"
        summary += f"Description: {idea.description}\n"
        if idea.clarified_summary:
            summary += f"Summary: {idea.clarified_summary}\n"
        summaries.append(summary)

    messages = [{"role": "user", "content": "\n".join(summaries)}]
    return _call(COMPARE_SYSTEM, messages)


# ── Finalize Stage ──────────────────────────────────────────────────────────

FINALIZE_SYSTEM = """You are helping someone create a concrete action plan for an idea they've decided to pursue.

Generate:
1. An action plan with the first 3-5 concrete steps
2. Resources needed (tools, skills, budget)
3. Potential blockers and how to mitigate them
4. A 2-week kickoff plan (what to do in week 1 vs week 2)

Be specific and actionable. No vague advice."""


def finalize_idea(idea: Idea) -> tuple[str, str]:
    """Generate action plan and next steps. Returns (action_plan, next_steps)."""
    tools = [{
        "name": "save_plan",
        "description": "Save the action plan",
        "input_schema": {
            "type": "object",
            "properties": {
                "action_plan": {"type": "string", "description": "Full action plan with steps, resources, blockers"},
                "next_steps": {"type": "string", "description": "Immediate next steps (what to do this week)"},
            },
            "required": ["action_plan", "next_steps"],
        },
    }]

    context = f"Idea: {idea.title}\nDescription: {idea.description}"
    if idea.clarified_summary:
        context += f"\nClarified Summary: {idea.clarified_summary}"
    if idea.scores:
        context += f"\nScores - Feasibility: {idea.scores.feasibility}, Impact: {idea.scores.impact}, Effort: {idea.scores.effort}, Excitement: {idea.scores.excitement}, Alignment: {idea.scores.alignment}"

    messages = [{"role": "user", "content": context}]
    result = json.loads(_call(FINALIZE_SYSTEM, messages, tools=tools))
    return result["action_plan"], result["next_steps"]
