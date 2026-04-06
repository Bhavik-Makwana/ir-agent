from agent import Agent
from tools import TOOL_DECLARATIONS, dispatch

INITIAL_MESSAGE = (
    "I received an alert saying I'm getting a lot of 500 errors on my billing service, "
    "help me investigate. The alert triggered at 2026-04-05 16:00"
)

def main():
    main_agent = Agent(
        name="Main-SRE",
        system_instruction="You are a senior SRE at Google.",
        tool_declarations=TOOL_DECLARATIONS,
        dispatch_func=dispatch
    )

    print("Starting investigation...")
    main_agent.run(INITIAL_MESSAGE)

if __name__ == "__main__":
    main()
