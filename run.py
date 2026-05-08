import argparse
import json
import logging
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yaml


def setup_logger(log_path: Path) -> logging.Logger:
    """Configures a logger that writes to both a file and standard output."""
    logger = logging.getLogger("SignalPipeline")
    logger.setLevel(logging.INFO)
    
    formatter = logging.Formatter('%(asctime)s | %(levelname)-8s | %(message)s')
    
    # File handler
    file_handler = logging.FileHandler(log_path, mode='w')
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    
    # Console handler for Docker logs
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    
    return logger


def write_metrics(output_path: Path, data: dict, is_success: bool = True):
    """Writes the strictly formatted JSON output."""
    if is_success:
        payload = {
            "version": data.get("version", "unknown"),
            "rows_processed": data.get("rows_processed", 0),
            "metric": "signal_rate",
            "value": round(data.get("value", 0.0), 4),
            "latency_ms": data.get("latency_ms", 0),
            "seed": data.get("seed", 0),
            "status": "success"
        }
    else:
        payload = {
            "version": data.get("version", "unknown"),
            "status": "error",
            "error_message": data.get("error_message", "Unknown error occurred")
        }

    with open(output_path, 'w') as f:
        json.dump(payload, f, indent=4)
        
    # Docker requirement: print final metrics JSON to stdout
    print(json.dumps(payload, indent=4))


def main():
    start_time = time.perf_counter()
    
    # 1. Parse CLI Arguments
    parser = argparse.ArgumentParser(description="Trading Signal Batch Job")
    parser.add_argument("--input", required=True, type=Path, help="Path to input CSV")
    parser.add_argument("--config", required=True, type=Path, help="Path to config YAML")
    parser.add_argument("--output", required=True, type=Path, help="Path to output JSON")
    parser.add_argument("--log-file", dest="log_file", required=True, type=Path, help="Path to log file")
    args = parser.parse_args()

    logger = setup_logger(args.log_file)
    logger.info("Job initialized. Loading configuration...")
    version_tag = "unknown" # Fallback if config fails

    try:
        # 2. Load & Validate Config
        if not args.config.exists():
            raise FileNotFoundError(f"Config file not found at {args.config}")
            
        with open(args.config, 'r') as f:
            config = yaml.safe_load(f)
            
        if not isinstance(config, dict):
            raise ValueError("Invalid config structure. Must be a YAML dictionary.")

        required_keys = {"seed", "window", "version"}
        if missing := required_keys - config.keys():
            raise KeyError(f"Config is missing required fields: {missing}")

        seed = int(config['seed'])
        window = int(config['window'])
        version_tag = str(config['version'])
        
        np.random.seed(seed)
        logger.info(f"Config validated. Version: {version_tag}, Window: {window}, Seed: {seed}")

        # 3. Load & Validate Dataset
        logger.info(f"Loading dataset from {args.input}...")
        if not args.input.exists():
            raise FileNotFoundError(f"Input file not found at {args.input}")
            
        # Catch empty files and parsing errors natively using Pandas
        try:
            # quoting=3 tells Pandas to ignore the quotes wrapping the lines
            df = pd.read_csv(args.input, quoting=3)
            # Remove quotes, strip whitespace, and standardize to lowercase
            df.columns = df.columns.str.replace('"', '').str.strip().str.lower()
        except pd.errors.EmptyDataError:
            raise ValueError("The input CSV file is completely empty.")
        except pd.errors.ParserError:
            raise ValueError("Invalid CSV format. Could not parse the file.")
            
        if df.empty:
            raise ValueError("The input CSV contains headers but no data rows.")
            
        if 'close' not in df.columns:
            raise KeyError("Required column 'close' is missing from the dataset.")

        rows_loaded = len(df)
        logger.info(f"Successfully loaded {rows_loaded} rows.")

        # 4. Processing: Rolling Mean & Signal
        logger.info("Computing rolling mean and generating signals...")
        
        # Compute rolling mean. First (window-1) rows become NaN.
        df['rolling_mean'] = df['close'].rolling(window=window).mean()
        
        # Vectorized signal generation: 1 if close > rolling_mean, else 0.
        # Note: pd.Series > NaN evaluates to False, so the first (window-1) rows get signal 0 natively.
        df['signal'] = np.where(df['close'] > df['rolling_mean'], 1, 0)

        # 5. Metrics Compilation
        signal_rate = float(df['signal'].mean())
        latency_ms = int((time.perf_counter() - start_time) * 1000)
        
        logger.info(f"Processing complete. Signal rate: {signal_rate:.4f}, Latency: {latency_ms}ms")

        # 6. Write Success Output
        write_metrics(
            output_path=args.output,
            data={
                "version": version_tag,
                "rows_processed": rows_loaded,
                "value": signal_rate,
                "latency_ms": latency_ms,
                "seed": seed
            },
            is_success=True
        )
        logger.info("Job finished successfully.")

    except Exception as e:
        # Catch-all for robust error handling
        error_msg = str(e)
        logger.error(f"Job failed: {error_msg}")
        
        write_metrics(
            output_path=args.output,
            data={
                "version": version_tag,
                "error_message": error_msg
            },
            is_success=False
        )
        sys.exit(1) # Ensure non-zero exit code on failure for Docker

if __name__ == "__main__":
    main()