"""Run the first AgentDesk feature from the terminal."""
import argparse

from dotenv import load_dotenv

from agentdesk.llm.router import ModelRouter
from agentdesk.services.support import answer_shipment
from agentdesk.tools.synthetic import SyntheticOrderTools


def main() -> None:
    parser = argparse.ArgumentParser(description="AgentDesk AI shipment demo")
    parser.add_argument("--order", default="ORD-1001")
    parser.add_argument("--question", default="Why is my shipment delayed?")
    args = parser.parse_args()
    load_dotenv()
    result = answer_shipment(args.question, args.order, SyntheticOrderTools(), ModelRouter())
    print(result.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
