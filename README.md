# MLOps Task 0 - Trading Signal Pipeline

This repository contains a reproducible, minimal MLOps batch job that computes a rolling mean on OHLCV financial data and generates binary trading signals.

## Local Run Instructions

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Run the pipeline:**
   ```bash
   python run.py --input data.csv --config config.yaml --output metrics.json --log-file run.log
   ```

## Docker Instructions

The application is containerized to ensure full reproducibility and deployment readiness.

1. **Build the Docker image:**
   ```bash
   docker build -t mlops-task .
   ```

2. **Run the Docker container:**
   ```bash
   docker run --rm mlops-task
   ```
   *Note: The script natively prints the final metrics JSON to stdout as required, and exits with code 0 on success.*

## Example Output (`metrics.json`)

Upon a successful run, the pipeline generates a structured JSON payload:

```json
{
    "version": "v1",
    "rows_processed": 10000,
    "metric": "signal_rate",
    "value": 0.4995,
    "latency_ms": 142,
    "seed": 42,
    "status": "success"
}
```