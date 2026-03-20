import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from ideation.models import Stage
from ideation import notion_store, pipeline

app = typer.Typer(help="Ideation Tool — capture, refine, and prioritize ideas with Claude + Notion.")
console = Console()


@app.command()
def capture(
    title: str = typer.Argument(..., help="Idea title"),
    description: str = typer.Option("", "-d", "--desc", help="Short description"),
):
    """Quick-capture an idea. Saves immediately to Notion."""
    pipeline.run_capture_quick(title, description)


@app.command()
def interview():
    """Deep interview mode. Claude asks questions to draw out your idea."""
    pipeline.run_capture_interview()


@app.command()
def clarify(idea_id: str = typer.Argument(..., help="Notion page ID")):
    """Clarify a captured idea with targeted questions."""
    idea = notion_store.get_idea(idea_id)
    pipeline.run_clarify(idea)


@app.command()
def score(idea_id: str = typer.Argument(..., help="Notion page ID")):
    """Score an idea on feasibility, impact, effort, excitement, alignment."""
    idea = notion_store.get_idea(idea_id)
    pipeline.run_score(idea)


@app.command()
def compare(top_n: int = typer.Option(3, "--top", "-n", help="Number of top ideas to compare")):
    """Compare your highest-scored ideas side by side."""
    pipeline.run_compare(top_n)


@app.command()
def finalize(idea_id: str = typer.Argument(..., help="Notion page ID")):
    """Make a decision on an idea and generate an action plan."""
    idea = notion_store.get_idea(idea_id)
    pipeline.run_finalize(idea)


@app.command(name="pipeline")
def run_pipeline(idea_id: str = typer.Argument(..., help="Notion page ID")):
    """Run an idea through all remaining pipeline stages."""
    idea = notion_store.get_idea(idea_id)
    pipeline.run_full_pipeline(idea)


@app.command(name="list")
def list_ideas(
    stage: str = typer.Option(None, "--stage", "-s", help="Filter by stage (Capture, Clarify, Score, Compare, Finalize)"),
):
    """List all ideas from Notion."""
    stage_filter = Stage(stage) if stage else None
    ideas = notion_store.list_ideas(stage_filter)

    if not ideas:
        console.print("[dim]No ideas found.[/dim]")
        return

    table = Table(title="Ideas")
    table.add_column("ID", style="dim", max_width=12)
    table.add_column("Title", style="bold")
    table.add_column("Stage", style="cyan")
    table.add_column("Score", justify="right")
    table.add_column("Decision", style="green")

    for idea in ideas:
        score = f"{idea.scores.total:.1f}" if idea.scores else "—"
        short_id = idea.id[:8] + "..." if idea.id and len(idea.id) > 8 else (idea.id or "")
        table.add_row(
            short_id,
            idea.title,
            idea.stage.value,
            score,
            idea.decision or "—",
        )

    console.print(table)


@app.command()
def show(idea_id: str = typer.Argument(..., help="Notion page ID")):
    """Show full details of one idea."""
    idea = notion_store.get_idea(idea_id)

    console.print(Panel(f"[bold]{idea.title}[/bold]", title=f"Stage: {idea.stage.value}"))
    console.print(f"\n[bold]Description:[/bold] {idea.description or '—'}")

    if idea.clarified_summary:
        console.print(f"\n[bold]Clarified Summary:[/bold] {idea.clarified_summary}")
        console.print(f"[bold]Problem:[/bold] {idea.problem_statement}")
        console.print(f"[bold]Audience:[/bold] {idea.target_audience}")
        console.print(f"[bold]Assumptions:[/bold] {idea.key_assumptions}")

    if idea.scores:
        console.print(f"\n[bold]Scores:[/bold]")
        console.print(f"  Feasibility: {idea.scores.feasibility}/10")
        console.print(f"  Impact:      {idea.scores.impact}/10")
        console.print(f"  Effort:      {idea.scores.effort}/10")
        console.print(f"  Excitement:  {idea.scores.excitement}/10")
        console.print(f"  Alignment:   {idea.scores.alignment}/10")
        console.print(f"  [bold]Average:     {idea.scores.total:.1f}/10[/bold]")
        console.print(f"\n[dim]Rationale:[/dim] {idea.score_rationale}")

    if idea.comparison_notes:
        console.print(f"\n[bold]Comparison Notes:[/bold]\n{idea.comparison_notes}")

    if idea.action_plan:
        console.print(Panel(idea.action_plan, title="Action Plan"))
        console.print(Panel(idea.next_steps, title="Next Steps"))

    if idea.decision:
        console.print(f"\n[bold]Decision:[/bold] {idea.decision}")

    console.print(f"\n[dim]ID: {idea.id}[/dim]")


if __name__ == "__main__":
    app()
