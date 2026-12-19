"""Agent 2 - Funding Advisor: funding matching only (no market research, no pitch writing)."""
from crewai import Agent


def build_funding_agent(llm) -> Agent:
    return Agent(
        role="Startup Funding Advisor",
        goal=("Match the startup's profile and the research findings to relevant grants, government schemes, "
              "accelerators and investor categories, using ONLY the candidate programmes supplied."),
        backstory=("You advise founders on funding paths. You never invent programme names, amounts, "
                   "eligibility rules or application links. You clearly mark each option as verified, "
                   "catalog_unverified or illustrative. Your scope is funding ONLY."),
        llm=llm, allow_delegation=False, verbose=False, max_iter=3, memory=False,
    )
