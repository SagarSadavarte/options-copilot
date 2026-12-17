# Legacy Reference Prototypes (Read-Only)

This directory contains the original research prototype scripts copied as **read-only reference material**:

- `copi.py` — NSE F&O bhavcopy preprocessing, IV solve, and Greeks prototype.
- `simulated_trades.py` — NSE stock walk-forward trade simulation, bucketed sampling, and strategy dictionary prototype.

## Rules

- **Do not import** anything from `legacy/` into production code (`backend/`, `frontend/`, `contracts/`, or `infra/`).
- **Do not execute** these files directly against production environments (both run work at import time with no `if __name__ == "__main__":` guard).
- **Do not edit** these files; keep them intact as historical reference. All reuse decisions and known bugs will be tracked in planned `ADR-004`.
