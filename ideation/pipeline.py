from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from ideation.models import Idea, Stage
from ideation import claude, notion_store

console = Console()


def run_capture_quick(title: str, description: str = "") -> Idea:
    """Quick capture: save an idea immediately."""
    idea = Idea(title=title, description=description, stage=Stage.CAPTURE)
    idea.id = notion_store.create_idea(idea)
    console.print(f"[green]Captured![/green] ID: {idea.id}")
    return idea


def run_capture_interview() -> Idea:
    """Interview mode: Claude asks questions to extract an idea."""
    console.print(Panel("Interview Mode — Claude will ask questions to draw out your idea.\nType 'quit' to exit.\n", title="Ideation Interview"))

    messages = [{"role": "user", "content": "I have an idea I'd like to explore. Help me flesh it out."}]

    # First Claude turn
    response = claude.run_interview_turn(messages)
    console.print(f"\n[bold cyan]Claude:[/bold cyan] {response}\n")
    messages.append({"role": "assistant", "content": response})

    while True:
        user_input = Prompt.ask("[bold yellow]You[/bold yellow]")
        if user_input.lower() == "quit":
            console.print("[dim]Interview cancelled.[/dim]")
            return None

        messages.append({"role": "user", "content": user_input})
        response = claude.run_interview_turn(messages)
        messages.append({"role": "assistant", "content": response})

        # Check if Claude has synthesized a final idea
        result = claude.parse_interview_result(response)
        if result:
            title, description = result
            console.print(f"\n[green]Idea extracted![/green]")
            console.print(f"  Title: {title}")
            console.print(f"  Description: {description}\n")

            idea = Idea(title=title, description=description, stage=Stage.CAPTURE)
            idea.id = notion_store.create_idea(idea)
            console.print(f"[green]Saved to Notion![/green] ID: {idea.id}")
            return idea

        console.print(f"\n[bold cyan]Claude:[/bold cyan] {response}\n")


def run_clarify(idea: Idea) -> Idea:
    """Clarify stage: Claude asks questions, user answers, Claude synthesizes."""
    console.print(Panel(f"Clarifying: {idea.title}", title="Clarify Stage"))

    # Get questions from Claude
    questions = claude.get_clarify_questions(idea)
    console.print(f"\n[bold cyan]Claude:[/bold cyan] {questions}\n")

    # Collect user answers
    console.print("[dim]Answer the questions above:[/dim]")
    answers = Prompt.ask("[bold yellow]Your answers[/bold yellow]")

    qa_text = f"Questions:\n{questions}\n\nAnswers:\n{answers}"

    # Synthesize
    console.print("\n[dim]Synthesizing...[/dim]")
    result = claude.synthesize_clarification(idea, qa_text)

    idea.problem_statement = result["problem_statement"]
    idea.target_audience = result["target_audience"]
    idea.key_assumptions = result["key_assumptions"]
    idea.clarified_summary = result["clarified_summary"]
    idea.stage = Stage.CLARIFY

    notion_store.update_idea(idea)
    console.print("[green]Clarification complete and saved![/green]")
    console.print(Panel(idea.clarified_summary, title="Clarified Summary"))
    return idea


def run_score(idea: Idea) -> Idea:
    """Score stage: Claude rates the idea, user can override."""
    console.print(Panel(f"Scoring: {idea.title}", title="Score Stage"))
    console.print("[dim]Getting Claude's assessment...[/dim]\n")

    scores, rationale = claude.score_idea(idea)

    console.print(f"  Feasibility: {scores.feasibility}/10")
    console.print(f"  Impact:      {scores.impact}/10")
    console.print(f"  Effort:      {scores.effort}/10 (10 = easy)")
    console.print(f"  Excitement:  {scores.excitement}/10")
    console.print(f"  Alignment:   {scores.alignment}/10")
    console.print(f"  [bold]Average:     {scores.total:.1f}/10[/bold]")
    console.print(f"\n[dim]Rationale:[/dim] {rationale}\n")

    # Offer to override
    override = Prompt.ask("Override any scores? (y/n)", default="n")
    if override.lower() == "y":
        scores.feasibility = int(Prompt.ask("Feasibility (1-10)", default=str(scores.feasibility)))
        scores.impact = int(Prompt.ask("Impact (1-10)", default=str(scores.impact)))
        scores.effort = int(Prompt.ask("Effort (1-10)", default=str(scores.effort)))
        scores.excitement = int(Prompt.ask("Excitement (1-10)", default=str(scores.excitement)))
        scores.alignment = int(Prompt.ask("Alignment (1-10)", default=str(scores.alignment)))

    idea.scores = scores
    idea.score_rationale = rationale
    idea.stage = Stage.SCORE

    notion_store.update_idea(idea)
    console.print(f"[green]Scores saved![/green] Average: {scores.total:.1f}/10")
    return idea


def run_compare(top_n: int = 3) -> str:
    """Compare top ideas side by side."""
    ideas = notion_store.get_top_ideas(top_n)
    if not ideas:
        console.print("[yellow]No scored ideas found. Score some ideas first.[/yellow]")
        return ""

    console.print(Panel(f"Comparing top {len(ideas)} ideas", title="Compare Stage"))
    console.print("[dim]Analyzing...[/dim]\n")

    comparison = claude.compare_ideas(ideas)
    console.print(comparison)

    # Save comparison notes to each idea
    for idea in ideas:
        idea.comparison_notes = comparison
        idea.stage = Stage.COMPARE
        notion_store.update_idea(idea)

    console.print("\n[green]Comparison saved to all compared ideas![/green]")
    return comparison


def run_finalize(idea: Idea) -> Idea:
    """Finalize stage: generate action plan."""
    console.print(Panel(f"Finalizing: {idea.title}", title="Finalize Stage"))

    decision = Prompt.ask("Decision", choices=["Selected", "Parked", "Rejected"])
    idea.decision = decision

    if decision == "Rejected":
        idea.stage = Stage.FINALIZE
        notion_store.update_idea(idea)
        console.print("[dim]Idea marked as rejected.[/dim]")
        return idea

    if decision == "Parked":
        idea.stage = Stage.FINALIZE
        notion_store.update_idea(idea)
        console.print("[dim]Idea parked for later.[/dim]")
        return idea

    console.print("[dim]Generating action plan...[/dim]\n")
    action_plan, next_steps = claude.finalize_idea(idea)

    idea.action_plan = action_plan
    idea.next_steps = next_steps
    idea.stage = Stage.FINALIZE

    notion_store.update_idea(idea)

    console.print(Panel(action_plan, title="Action Plan"))
    console.print(Panel(next_steps, title="Next Steps"))
    console.print("[green]Idea finalized and saved![/green]")
    return idea


def run_full_pipeline(idea: Idea) -> Idea:
    """Run an idea through all remaining stages."""
    stages = [Stage.CAPTURE, Stage.CLARIFY, Stage.SCORE, Stage.COMPARE, Stage.FINALIZE]
    current_idx = stages.index(idea.stage)

    for stage in stages[current_idx + 1:]:
        if stage == Stage.CLARIFY:
            idea = run_clarify(idea)
        elif stage == Stage.SCORE:
            idea = run_score(idea)
        elif stage == Stage.COMPARE:
            run_compare()
            # Refresh the idea from Notion since compare updates it
            idea = notion_store.get_idea(idea.id)
        elif stage == Stage.FINALIZE:
            idea = run_finalize(idea)

    return idea
