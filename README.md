# Renaissance Algo Trade

Event-driven paper-trading agent for Indian equities with a composite momentum plus mean-reversion signal stack, regime-aware signal weighting, and hard risk controls.

## What it does

- Fuses 4 signals into one composite score:
  - multi-period momentum over 5, 10, and 20 bars with `tanh` normalization
  - 20-bar mean reversion using Z-score
  - RSI(14) confirmation
  - Bollinger `%B`
- Applies regime logic:
  - momentum and mean reversion aligned: `1.2x` boost
  - momentum and mean reversion conflicted: `0.6x` dampening
- Enforces risk constraints:
  - max position size `8%`
  - fractional Kelly sizing `25%`
  - stop loss `3%`
  - take profit `6%`
  - daily loss circuit breaker `2%`
  - portfolio drawdown halt `10%`
  - minimum signal confidence `55%`
- Simulates paper execution with slippage and fees for a more realistic fill path.

## Project layout

- `src/renaissance_algo_trade/agent.py`: trading loop and orchestration
- `src/renaissance_algo_trade/signals.py`: composite signal engine
- `src/renaissance_algo_trade/risk.py`: risk rules and halts
- `src/renaissance_algo_trade/paper_broker.py`: in-memory paper execution
- `src/renaissance_algo_trade/market.py`: CSV loader and sample bar generator
- `tests/test_agent.py`: smoke tests

## Run it

Use the local virtual environment Python:

```powershell
venv\Scripts\python.exe run_agent.py generate-data
venv\Scripts\python.exe run_agent.py run --data data/sample.generated.csv
venv\Scripts\python.exe run_agent.py serve-ui --data data/sample.generated.csv
venv\Scripts\python.exe run_agent.py serve-live-ui --data data/sample.generated.csv
```

If you prefer the module path, set `PYTHONPATH=src`:

```powershell
$env:PYTHONPATH="src"
venv\Scripts\python.exe -m renaissance_algo_trade.main generate-data
venv\Scripts\python.exe -m renaissance_algo_trade.main run --data data/sample.generated.csv
venv\Scripts\python.exe -m renaissance_algo_trade.main serve-ui --data data/sample.generated.csv
venv\Scripts\python.exe -m renaissance_algo_trade.main serve-live-ui --data data/sample.generated.csv
venv\Scripts\python.exe -m unittest discover -s tests
```

## Important note

This is a paper-trading engine. It does **not** imitate proprietary JPMorgan or Renaissance Technologies systems, and it should not be treated as production-ready live trading software without broker integration, compliance review, exchange-approved market data, stronger backtesting, monitoring, and operational safeguards.
