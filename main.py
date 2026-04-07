import logging
from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(level=logging.WARNING)

from investigation import run_investigation
from simulation import set_scenario

if __name__ == "__main__":
    # Switch scenario here to test different failure modes:
    # set_scenario("payment_gateway_outage")
    set_scenario("db_connection_exhaustion")

    print("Starting investigation...")
    conclusion = run_investigation()
    print("\n=== Final conclusion ===")
    print(conclusion)
