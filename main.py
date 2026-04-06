from agent import Agent
from tools import TOOL_DECLARATIONS, dispatch
from skills import get_available_skills

INITIAL_MESSAGE = (
    "I received an alert saying I'm getting a lot of 500 errors on my billing service, "
    "help me investigate. The alert triggered at 2026-04-05 16:00"
    "Come up with three hypotheses to explore."
)

def main():
    available_skills = get_available_skills()
    system_instruction = f"""You are a senior SRE at Google. 
        When investigating an issue:
        1. Use 'explore_hypotheses' to launch parallel investigations.
        2. Use 'update_context' to record facts about assets.
        3. Use 'add_edge' to map dependencies (e.g., 'billing-service' depends_on 'billing-db').
        4. Use 'read_context' to review the entire graph (nodes and edges) to identify root causes.
        5. Use 'activate_skill' to load specialized instructions for specific tasks.
        6. Call 'resolved' when the investigation is complete.
        
        When investigating make sure you have a good reason to suggest a root cause/mitigating action.
        Perform  thorough analysis, we care about customer impact as a guidance on how to triage the
        issue.

        {available_skills}
        """

    main_agent = Agent(
        name="Main-SRE",
        system_instruction=system_instruction,
        tool_declarations=TOOL_DECLARATIONS,
        dispatch_func=dispatch
    )

    print("Starting investigation...")
    main_agent.run(INITIAL_MESSAGE)

if __name__ == "__main__":
    main()
