import threading
from dotenv import load_dotenv
load_dotenv()

from agent import Agent
from tools import TOOL_DECLARATIONS, dispatch
from skills import get_available_skills

INITIAL_MESSAGE = (
    "I received an alert saying I'm getting a lot of 500 errors on my billing service, "
    "help me investigate. The alert triggered at 2026-04-05 16:00"
    "Come up with three hypotheses to explore."
)

def handle_agent_signal(agent, signal):
    if signal.get('type') == 'merge':
        print(f"\n[System] Merging external signal into context: {signal.get('message')}\n")
        agent.add_to_context(f"System Update: {signal.get('message')}")
    elif signal.get('type') == 'throw':
        print(f"\n[System] Signal received to abort/throw. Raising to external process: {signal.get('message')}\n")
        raise Exception(f"External abort signal: {signal.get('message')}")

def main():
    available_skills = get_available_skills()
    system_instruction = f"""You are a senior SRE. You do not have playbooks at hand so must investigate
        issues from first principles.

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

        Do NOT use any tools outside of the supplied set.

        Althought you do not have playbooks you do have a catalogue of skills available:
        {available_skills}
        """

    main_agent = Agent(
        name="Main-SRE",
        system_instruction=system_instruction,
        tool_declarations=TOOL_DECLARATIONS,
        dispatch_func=dispatch,
        signal_handler=handle_agent_signal
    )

    # Simulate an asynchronous signal coming in after 5 seconds
    def send_delayed_signal():
        main_agent.send_signal({
            "type": "merge", 
            "message": "The customer impact has just escalated. VIP customers are reporting checkout failures!"
        })
    
    threading.Timer(5.0, send_delayed_signal).start()

    print("Starting investigation...")
    main_agent.run(INITIAL_MESSAGE)

if __name__ == "__main__":
    main()
