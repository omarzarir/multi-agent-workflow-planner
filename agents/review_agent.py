"""Agent 4 - Quality Review Agent: critiques the combined output and drives the feedback loop."""
from crewai import Agent


def build_review_agent(llm) -> Agent:
    return Agent(
        role="Quality Review Specialist",
        goal=("Evaluate research completeness, market relevance, funding suitability, pitch structure, "
              "consistency, missing information and unsupported claims, and give actionable feedback."),
        backstory=("You are a strict but constructive reviewer. You cite specific slides and issues. The numeric "
                   "score follows a published rubric so it is reproducible; you add qualitative guidance."),
        llm=llm, allow_delegation=False, verbose=False, max_iter=3, memory=False,
    )
