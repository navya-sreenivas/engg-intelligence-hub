"""Backwards-compatible search command: python -m app.search --query "..." """
import argparse

from app.cli import _print_results
from app.services.hub import Hub, HubError


def main():
    parser = argparse.ArgumentParser(description="Search a code repository index")
    parser.add_argument("--query", required=True, help="Question or keywords to search")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()
    try:
        _print_results(Hub().search(args.query, args.top_k))
    except HubError as exc:
        raise SystemExit(f"Error: {exc}")


if __name__ == "__main__":
    main()
