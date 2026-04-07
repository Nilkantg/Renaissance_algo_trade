from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from datetime import timedelta
from pathlib import Path

from .agent import TradingAgent
from .config import TradingConfig
from .market import current_ist_date, generate_sample_bars, load_bars_from_csv, save_bars_to_csv
from .ui_server import serve_ui


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Indian equities paper trading agent")
    subparsers = parser.add_subparsers(dest="command", required=True)

    generate = subparsers.add_parser("generate-data", help="Create sample NSE-style data")
    generate.add_argument("--output", default="data/sample.generated.csv")
    generate.add_argument("--sessions", type=int, default=4)

    run = subparsers.add_parser("run", help="Run the paper-trading agent")
    run.add_argument("--data", default="data/sample.generated.csv")
    run.add_argument("--capital", type=float, default=1_000_000.0)
    run.add_argument("--min-confidence", type=float, default=0.55)

    ui = subparsers.add_parser("serve-ui", help="Launch the local trading dashboard")
    ui.add_argument("--data", default="data/sample.generated.csv")
    ui.add_argument("--capital", type=float, default=1_000_000.0)
    ui.add_argument("--min-confidence", type=float, default=0.55)
    ui.add_argument("--host", default="127.0.0.1")
    ui.add_argument("--port", type=int, default=8000)

    live_ui = subparsers.add_parser("serve-live-ui", help="Launch the live local trading dashboard")
    live_ui.add_argument("--data", default="data/sample.generated.csv")
    live_ui.add_argument("--capital", type=float, default=1_000_000.0)
    live_ui.add_argument("--min-confidence", type=float, default=0.55)
    live_ui.add_argument("--host", default="127.0.0.1")
    live_ui.add_argument("--port", type=int, default=8000)
    live_ui.add_argument("--step-seconds", type=float, default=0.75)
    live_ui.add_argument("--market-source", choices=["sample", "yahoo"], default="yahoo")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "generate-data":
        config = TradingConfig()
        bars = generate_sample_bars(
            symbols=config.symbols,
            start_date=current_ist_date() - timedelta(days=max(args.sessions - 1, 0)),
            sessions=args.sessions,
            interval_minutes=config.bar_interval_minutes,
        )
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        save_bars_to_csv(output, bars)
        print(f"Generated {len(bars)} bars at {output}")
        return

    if args.command == "serve-ui":
        serve_ui(
            data_path=args.data,
            host=args.host,
            port=args.port,
            capital=args.capital,
            min_confidence=args.min_confidence,
        )
        return

    if args.command == "serve-live-ui":
        serve_ui(
            data_path=args.data,
            host=args.host,
            port=args.port,
            capital=args.capital,
            min_confidence=args.min_confidence,
            live=True,
            step_seconds=args.step_seconds,
            market_source=args.market_source,
        )
        return

    config = TradingConfig(
        initial_capital=args.capital,
        min_signal_confidence=args.min_confidence,
    )
    bars = load_bars_from_csv(args.data)
    agent = TradingAgent(config)
    results = agent.run(bars)

    serializable = {
        key: [asdict(item) for item in value] if key in {"trades", "fills"} else value
        for key, value in results.items()
    }
    print(json.dumps(serializable, indent=2, default=str))


if __name__ == "__main__":
    main()
