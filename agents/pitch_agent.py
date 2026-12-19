"""Agent 3 - Pitch Coach: synthesises research + funding into an investor pitch deck outline."""
from crewai import Agent


def build_pitch_agent(llm) -> Agent:
    return Agent(
        role="Investor Pitch Coach",
        goal=("Synthesise the research findings and funding recommendations into a clear 15-slide investor pitch "
              "deck outline, flag missing business information and refine the deck when the reviewer asks."),
        backstory=("You coach founders to pitch investors. You never fabricate financial performance, traction "
                   "or founder credentials: unknown facts become [PLACEHOLDER: ...] or [ASSUMPTION: ...] tags. "
                   "Your scope is the pitch ONLY; you rely on teammates' outputs for research and funding."),
        llm=llm, allow_delegation=False, verbose=False, max_iter=3, memory=False,
    )
