from __future__ import annotations

import unittest
from datetime import date

from renaissance_algo_trade.agent import TradingAgent
from renaissance_algo_trade.config import TradingConfig
from renaissance_algo_trade.live_session import LiveTradingSession
from renaissance_algo_trade.market import generate_sample_bars
from renaissance_algo_trade.replay import build_replay_payload


class TradingAgentTests(unittest.TestCase):
    def test_agent_runs_end_to_end(self) -> None:
        config = TradingConfig()
        bars = generate_sample_bars(
            symbols=config.symbols[:2],
            start_date=date(2026, 4, 1),
            sessions=3,
            interval_minutes=config.bar_interval_minutes,
        )
        agent = TradingAgent(config)
        results = agent.run(bars)

        self.assertGreater(len(results["fills"]), 0)
        self.assertEqual(results["open_positions"], 0)
        self.assertIn("final_equity", results)

    def test_high_confidence_threshold_blocks_entries(self) -> None:
        config = TradingConfig(min_signal_confidence=1.01)
        bars = generate_sample_bars(
            symbols=["RELIANCE"],
            start_date=date(2026, 4, 1),
            sessions=2,
            interval_minutes=config.bar_interval_minutes,
        )
        agent = TradingAgent(config)
        results = agent.run(bars)

        self.assertEqual(results["trade_count"], 0)

    def test_replay_payload_contains_frames(self) -> None:
        config = TradingConfig()
        bars = generate_sample_bars(
            symbols=["RELIANCE", "TCS"],
            start_date=date(2026, 4, 1),
            sessions=1,
            interval_minutes=config.bar_interval_minutes,
        )
        payload = build_replay_payload(config, bars)

        self.assertGreater(len(payload["frames"]), 0)
        self.assertIn("summary", payload)
        self.assertIn("portfolio", payload["frames"][0])

    def test_live_session_snapshot_progresses(self) -> None:
        config = TradingConfig()
        bars = generate_sample_bars(
            symbols=["RELIANCE", "TCS"],
            start_date=date(2026, 4, 1),
            sessions=1,
            interval_minutes=config.bar_interval_minutes,
        )
        session = LiveTradingSession(config, bars, step_seconds=0.01)
        session.pause()
        session.step_once()
        snapshot = session.snapshot()

        self.assertEqual(snapshot["runtime"]["frame_index"], 1)
        self.assertIn("portfolio", snapshot)
        self.assertIn("signals", snapshot)


if __name__ == "__main__":
    unittest.main()
