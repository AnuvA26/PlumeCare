"""Train a Good/Bad poultry-environment Random Forest classifier.

Run from the PoultryFarm project root:
    python -m ml.train data/poultry_environment_good_bad.csv

Good = all eight valid sensor values are within the user's inclusive ranges.
Bad  = at least one valid sensor value is outside its specified range.

The supplied dataset is synthetic and labels are generated from these same
threshold rules. Metrics are software-pipeline checks, not real-farm validation.
"""
import argparse
import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeClassifier

from .inference import FEATURES, MODEL_PATH

LABELS = ["Good", "Bad"]


def train(csv_path, label_col="label", output=MODEL_PATH, test_size=0.20, validation_size=0.20):
    df = pd.read_csv(csv_path)
    required = FEATURES + [label_col]
    missing = set(required) - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")

    df = df.copy()
    for feature in FEATURES:
        df[feature] = pd.to_numeric(df[feature], errors="coerce")

    df[label_col] = df[label_col].astype(str).str.strip().str.title()

    # Invalid DHT readings are sensor faults, not environmental Bad labels.
    for column in ("dht1_valid", "dht2_valid"):
        if column in df:
            df = df[df[column].astype(str).str.lower().isin(["1", "1.0", "true"])]

    df = df.dropna(subset=FEATURES + [label_col]).drop_duplicates(
        subset=FEATURES + [label_col]
    ).reset_index(drop=True)

    # Plausibility checks only; actual normal/bad class boundaries are encoded
    # in the labels according to the user's threshold ranges.
    for feature in FEATURES:
        if feature.startswith("temperature"):
            lo, hi = -40, 80
        elif feature.startswith("humidity"):
            lo, hi = 0, 100
        else:
            lo, hi = 0, 4095
        df = df[df[feature].between(lo, hi)]

    found = set(df[label_col].unique())
    if found != set(LABELS):
        raise ValueError(f"Dataset must contain exactly both labels {LABELS}; found {sorted(found)}")

    if len(df) < 100:
        raise ValueError("At least 100 valid rows are required for this training workflow.")

    # Stratified random split is appropriate for this shuffled synthetic dataset.
    # For future real farm data, use a separate later time period as an
    # independent final test set to avoid temporal leakage.
    test_fraction = float(test_size)
    val_fraction = float(validation_size)
    if not (0.05 <= test_fraction <= 0.40 and 0.05 <= val_fraction <= 0.40
            and test_fraction + val_fraction < 0.70):
        raise ValueError("Use test_size and validation_size between 0.05 and 0.40; sum must be below 0.70.")

    train_val, test_df = train_test_split(
        df, test_size=test_fraction, random_state=42, stratify=df[label_col]
    )
    relative_val = val_fraction / (1.0 - test_fraction)
    train_df, val_df = train_test_split(
        train_val, test_size=relative_val, random_state=43, stratify=train_val[label_col]
    )

    model = RandomForestClassifier(
        n_estimators=250,
        min_samples_leaf=2,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1,
    )
    baseline = DecisionTreeClassifier(random_state=42, class_weight="balanced")

    X_train, y_train = train_df[FEATURES], train_df[label_col]
    model.fit(X_train, y_train)
    baseline.fit(X_train, y_train)

    report = {
        "rows_used": int(len(df)),
        "class_counts": {str(k): int(v) for k, v in df[label_col].value_counts().items()},
        "split": {
            "train": int(len(train_df)),
            "validation": int(len(val_df)),
            "test": int(len(test_df)),
        },
        "labels": LABELS,
        "normal_ranges_inclusive": {
            "temperature1_c": [20, 32],
            "humidity1_percent": [35, 80],
            "temperature2_c": [20, 32],
            "humidity2_percent": [35, 80],
            "mq135_1_raw": [800, 1250],
            "mq135_2_raw": [1000, 2000],
            "ldr1_raw": [200, 650],
            "ldr2_raw": [200, 650],
        },
        "model": "RandomForestClassifier",
        "baseline": "DecisionTreeClassifier",
        "data_notice": (
            "Synthetic educational data. Labels are generated using the same "
            "threshold rules; scores do not establish real-world poultry safety "
            "or generalization."
        ),
        "feature_importance": {
            name: float(value)
            for name, value in zip(FEATURES, model.feature_importances_)
        },
    }

    for split_name, part in (("validation", val_df), ("test", test_df)):
        actual = part[label_col]
        prediction = model.predict(part[FEATURES])
        report[split_name] = {
            "accuracy": float(accuracy_score(actual, prediction)),
            "classification_report": classification_report(
                actual, prediction, labels=LABELS, output_dict=True, zero_division=0
            ),
            "confusion_matrix": confusion_matrix(actual, prediction, labels=LABELS).tolist(),
            "decision_tree_accuracy": float(
                accuracy_score(actual, baseline.predict(part[FEATURES]))
            ),
        }

    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_suffix(".tmp")
    joblib.dump({"model": model, "features": FEATURES}, temp)
    temp.replace(output)

    evaluation_path = output.with_name("evaluation.json")
    evaluation_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(json.dumps(report, indent=2))
    print(f"\nSaved model: {output}")
    print(f"Saved evaluation: {evaluation_path}")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("csv")
    parser.add_argument("--label-column", default="label")
    parser.add_argument("--output", type=Path, default=MODEL_PATH)
    parser.add_argument("--test-size", type=float, default=0.20)
    parser.add_argument("--validation-size", type=float, default=0.20)
    args = parser.parse_args()
    train(args.csv, args.label_column, args.output, args.test_size, args.validation_size)
