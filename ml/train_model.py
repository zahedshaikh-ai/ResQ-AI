"""
ml/train_model.py
-----------------
ResQ AI Predictive Disaster Risk Model Trainer.

Trains a multi-class Softmax Logistic Classifier using standard Python math
and saves the trained weights, scaler parameters, and metadata to `risk_model.pkl`.
Zero external dependencies required (no numpy or scikit-learn required).
"""

from datetime import datetime, timezone
import math
import os
import pickle
import random
from typing import Any, Dict, List, Tuple

FEATURE_NAMES = [
    "temperature",  # in Celsius
    "humidity",     # in %
    "wind_speed",   # in km/h
    "cloud_cover",  # in %
    "pressure",     # in hPa
    "aqi",          # in index 1-500
]

CLASSES = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
NUM_CLASSES = len(CLASSES)
NUM_FEATURES = len(FEATURE_NAMES)

MODEL_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(MODEL_DIR, "risk_model.pkl")


def generate_synthetic_dataset(num_samples: int = 1200) -> List[Tuple[List[float], int]]:
    """
    Generates realistic, physically grounded synthetic weather observation
    records and corresponding ground truth risk classifications.
    """
    random.seed(42)
    dataset = []

    # Distribution counts
    samples_per_class = num_samples // 4

    # 1. LOW Risk: Calm, pleasant weather
    for _ in range(samples_per_class):
        temp = random.uniform(18.0, 32.0)
        humidity = random.uniform(35.0, 65.0)
        wind = random.uniform(2.0, 20.0)
        clouds = random.uniform(0.0, 45.0)
        pressure = random.uniform(1012.0, 1020.0)
        aqi = random.uniform(20.0, 80.0)
        dataset.append(([temp, humidity, wind, clouds, pressure, aqi], 0))

    # 2. MEDIUM Risk: Advisory level conditions (moderate heat, gusty wind, or moderate rain)
    for _ in range(samples_per_class):
        scenario = random.choice(["heat", "wind", "rain", "smog"])
        if scenario == "heat":
            temp = random.uniform(33.0, 39.0)
            humidity = random.uniform(50.0, 75.0)
            wind = random.uniform(10.0, 30.0)
            clouds = random.uniform(10.0, 60.0)
            pressure = random.uniform(1008.0, 1014.0)
            aqi = random.uniform(60.0, 120.0)
        elif scenario == "wind":
            temp = random.uniform(20.0, 30.0)
            humidity = random.uniform(40.0, 70.0)
            wind = random.uniform(35.0, 52.0)
            clouds = random.uniform(40.0, 80.0)
            pressure = random.uniform(1005.0, 1012.0)
            aqi = random.uniform(40.0, 100.0)
        elif scenario == "rain":
            temp = random.uniform(22.0, 28.0)
            humidity = random.uniform(75.0, 90.0)
            wind = random.uniform(20.0, 40.0)
            clouds = random.uniform(75.0, 95.0)
            pressure = random.uniform(1004.0, 1010.0)
            aqi = random.uniform(30.0, 90.0)
        else:  # smog
            temp = random.uniform(18.0, 28.0)
            humidity = random.uniform(40.0, 70.0)
            wind = random.uniform(2.0, 15.0)
            clouds = random.uniform(20.0, 60.0)
            pressure = random.uniform(1010.0, 1018.0)
            aqi = random.uniform(150.0, 220.0)
        dataset.append(([temp, humidity, wind, clouds, pressure, aqi], 1))

    # 3. HIGH Risk: Severe storm warning, wildfire condition, or hazardous air
    for _ in range(samples_per_class):
        scenario = random.choice(["storm", "wildfire_danger", "deluge", "severe_smog"])
        if scenario == "storm":
            temp = random.uniform(24.0, 32.0)
            humidity = random.uniform(85.0, 98.0)
            wind = random.uniform(55.0, 80.0)
            clouds = random.uniform(85.0, 100.0)
            pressure = random.uniform(992.0, 1002.0)
            aqi = random.uniform(50.0, 130.0)
        elif scenario == "wildfire_danger":
            temp = random.uniform(40.0, 46.0)
            humidity = random.uniform(10.0, 25.0)
            wind = random.uniform(40.0, 65.0)
            clouds = random.uniform(0.0, 30.0)
            pressure = random.uniform(1002.0, 1010.0)
            aqi = random.uniform(120.0, 240.0)
        elif scenario == "deluge":
            temp = random.uniform(22.0, 29.0)
            humidity = random.uniform(90.0, 100.0)
            wind = random.uniform(40.0, 60.0)
            clouds = random.uniform(95.0, 100.0)
            pressure = random.uniform(995.0, 1004.0)
            aqi = random.uniform(40.0, 100.0)
        else:  # severe_smog
            temp = random.uniform(20.0, 30.0)
            humidity = random.uniform(50.0, 80.0)
            wind = random.uniform(1.0, 10.0)
            clouds = random.uniform(40.0, 80.0)
            pressure = random.uniform(1012.0, 1022.0)
            aqi = random.uniform(250.0, 350.0)
        dataset.append(([temp, humidity, wind, clouds, pressure, aqi], 2))

    # 4. CRITICAL Risk: Catastrophic cyclone, flash flood hurricane, extreme toxics
    for _ in range(samples_per_class):
        scenario = random.choice(["cyclone", "catastrophic_flood", "toxic_air_extreme"])
        if scenario == "cyclone":
            temp = random.uniform(25.0, 34.0)
            humidity = random.uniform(92.0, 100.0)
            wind = random.uniform(85.0, 150.0)
            clouds = random.uniform(95.0, 100.0)
            pressure = random.uniform(950.0, 988.0)
            aqi = random.uniform(60.0, 180.0)
        elif scenario == "catastrophic_flood":
            temp = random.uniform(22.0, 28.0)
            humidity = random.uniform(96.0, 100.0)
            wind = random.uniform(65.0, 110.0)
            clouds = random.uniform(98.0, 100.0)
            pressure = random.uniform(970.0, 992.0)
            aqi = random.uniform(50.0, 120.0)
        else:  # toxic air / dust explosion
            temp = random.uniform(38.0, 48.0)
            humidity = random.uniform(15.0, 40.0)
            wind = random.uniform(60.0, 95.0)
            clouds = random.uniform(50.0, 100.0)
            pressure = random.uniform(990.0, 1008.0)
            aqi = random.uniform(380.0, 500.0)
        dataset.append(([temp, humidity, wind, clouds, pressure, aqi], 3))

    random.shuffle(dataset)
    return dataset


def compute_scaler(features: List[List[float]]) -> Tuple[List[float], List[float]]:
    """Calculates means and standard deviations for z-score normalization."""
    num_samples = len(features)
    means = [0.0] * NUM_FEATURES
    stds = [0.0] * NUM_FEATURES

    for row in features:
        for j in range(NUM_FEATURES):
            means[j] += row[j]
    means = [m / num_samples for m in means]

    for row in features:
        for j in range(NUM_FEATURES):
            stds[j] += (row[j] - means[j]) ** 2
    stds = [math.sqrt(s / num_samples) or 1.0 for s in stds]

    return means, stds


def normalize(x: List[float], means: List[float], stds: List[float]) -> List[float]:
    return [(x[j] - means[j]) / stds[j] for j in range(NUM_FEATURES)]


def softmax(logits: List[float]) -> List[float]:
    max_logit = max(logits)
    exps = [math.exp(logit - max_logit) for logit in logits]
    sum_exps = sum(exps)
    return [e / sum_exps for e in exps]


def _fit_softmax(
    train_X: List[List[float]],
    train_y: List[int],
    epochs: int = 400,
    lr: float = 0.05,
) -> Tuple[List[List[float]], List[float], List[float], List[float]]:
    """Fits z-score scaler on train_X only and trains softmax weights via GD."""
    means, stds = compute_scaler(train_X)
    norm_train_X = [normalize(x, means, stds) for x in train_X]

    weights = [[0.0 for _ in range(NUM_FEATURES)] for _ in range(NUM_CLASSES)]
    biases = [0.0 for _ in range(NUM_CLASSES)]
    m = len(norm_train_X)

    for _epoch in range(epochs):
        grad_w = [[0.0 for _ in range(NUM_FEATURES)] for _ in range(NUM_CLASSES)]
        grad_b = [0.0 for _ in range(NUM_CLASSES)]

        for i in range(m):
            xi = norm_train_X[i]
            target_class = train_y[i]
            logits = [
                sum(weights[c][j] * xi[j] for j in range(NUM_FEATURES)) + biases[c]
                for c in range(NUM_CLASSES)
            ]
            probs = softmax(logits)

            for c in range(NUM_CLASSES):
                err = probs[c] - (1.0 if c == target_class else 0.0)
                grad_b[c] += err
                for j in range(NUM_FEATURES):
                    grad_w[c][j] += err * xi[j]

        for c in range(NUM_CLASSES):
            biases[c] -= (lr / m) * grad_b[c]
            for j in range(NUM_FEATURES):
                weights[c][j] -= (lr / m) * grad_w[c][j] + (0.0001 * weights[c][j])

    return weights, biases, means, stds


def _predict_batch(
    raw_X: List[List[float]],
    weights: List[List[float]],
    biases: List[float],
    means: List[float],
    stds: List[float],
) -> List[int]:
    """Normalizes input rows with fitted scaler parameters and predicts class IDs."""
    preds: List[int] = []
    for raw_x in raw_X:
        xi = normalize(raw_x, means, stds)
        logits = [
            sum(weights[c][j] * xi[j] for j in range(NUM_FEATURES)) + biases[c]
            for c in range(NUM_CLASSES)
        ]
        preds.append(max(range(NUM_CLASSES), key=lambda c: logits[c]))
    return preds


def stratified_train_test_split(
    dataset: List[Tuple[List[float], int]],
    test_ratio: float = 0.2,
    seed: int = 42,
) -> Tuple[List[Tuple[List[float], int]], List[Tuple[List[float], int]]]:
    """Splits dataset preserving exact class proportions without leakage."""
    rng = random.Random(seed)
    by_class: Dict[int, List[Tuple[List[float], int]]] = {c: [] for c in range(NUM_CLASSES)}
    for item in dataset:
        by_class[item[1]].append(item)

    train_data: List[Tuple[List[float], int]] = []
    test_data: List[Tuple[List[float], int]] = []
    for c in range(NUM_CLASSES):
        bucket = list(by_class[c])
        rng.shuffle(bucket)
        n_test = max(1, int(len(bucket) * test_ratio))
        test_data.extend(bucket[:n_test])
        train_data.extend(bucket[n_test:])

    rng.shuffle(train_data)
    rng.shuffle(test_data)
    return train_data, test_data


def evaluate_predictions(y_true: List[int], y_pred: List[int]) -> Dict[str, Any]:
    """Computes accuracy, per-class Precision/Recall/F1, Macro F1, and 4x4 confusion matrix."""
    cm = [[0 for _ in range(NUM_CLASSES)] for _ in range(NUM_CLASSES)]
    for t, p in zip(y_true, y_pred):
        cm[t][p] += 1

    total = len(y_true)
    correct = sum(cm[i][i] for i in range(NUM_CLASSES))
    accuracy = round(correct / total, 4) if total > 0 else 0.0

    per_class: Dict[str, Dict[str, Any]] = {}
    for c in range(NUM_CLASSES):
        label = CLASSES[c]
        tp = cm[c][c]
        fp = sum(cm[r][c] for r in range(NUM_CLASSES) if r != c)
        fn = sum(cm[c][p] for p in range(NUM_CLASSES) if p != c)
        support = sum(cm[c])

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

        per_class[label] = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "support": support,
        }

    macro_f1 = round(sum(per_class[CLASSES[c]]["f1"] for c in range(NUM_CLASSES)) / NUM_CLASSES, 4)
    labeled_cm = {
        CLASSES[r]: {CLASSES[c]: cm[r][c] for c in range(NUM_CLASSES)}
        for r in range(NUM_CLASSES)
    }

    return {
        "accuracy": accuracy,
        "correct": correct,
        "total": total,
        "macro_f1": macro_f1,
        "per_class": per_class,
        "confusion_matrix": cm,
        "confusion_matrix_labeled": labeled_cm,
    }


def stratified_k_fold_cv(
    dataset: List[Tuple[List[float], int]],
    k: int = 5,
    epochs: int = 400,
    lr: float = 0.05,
    seed: int = 42,
) -> Dict[str, Any]:
    """Runs k-fold stratified cross-validation fitting scaler strictly inside each fold."""
    rng = random.Random(seed)
    folds: List[List[Tuple[List[float], int]]] = [[] for _ in range(k)]

    for c in range(NUM_CLASSES):
        bucket = [item for item in dataset if item[1] == c]
        rng.shuffle(bucket)
        for idx, item in enumerate(bucket):
            folds[idx % k].append(item)

    fold_accuracies: List[float] = []
    fold_macro_f1s: List[float] = []

    for fold_idx in range(k):
        val_data = folds[fold_idx]
        train_data = [row for i, f in enumerate(folds) if i != fold_idx for row in f]

        weights, biases, means, stds = _fit_softmax(
            [x for x, _ in train_data],
            [y for _, y in train_data],
            epochs=epochs,
            lr=lr,
        )
        val_preds = _predict_batch([x for x, _ in val_data], weights, biases, means, stds)
        fold_metrics = evaluate_predictions([y for _, y in val_data], val_preds)
        fold_accuracies.append(fold_metrics["accuracy"])
        fold_macro_f1s.append(fold_metrics["macro_f1"])

    mean_acc = sum(fold_accuracies) / k
    std_acc = math.sqrt(sum((a - mean_acc) ** 2 for a in fold_accuracies) / k)
    mean_f1 = sum(fold_macro_f1s) / k

    return {
        "k": k,
        "fold_accuracies": fold_accuracies,
        "fold_macro_f1s": fold_macro_f1s,
        "mean_accuracy": round(mean_acc, 4),
        "std_accuracy": round(std_acc, 4),
        "mean_macro_f1": round(mean_f1, 4),
    }


def train_model(epochs: int = 400, lr: float = 0.05) -> Dict[str, Any]:
    dataset = generate_synthetic_dataset(1600)

    # 5-fold Stratified Cross-Validation (per-fold scaler fitting prevents leakage)
    cv_metrics = stratified_k_fold_cv(dataset, k=5, epochs=epochs, lr=lr, seed=42)

    # Stratified 80/20 holdout evaluation
    train_data, test_data = stratified_train_test_split(dataset, test_ratio=0.2, seed=42)
    train_X = [x for x, _ in train_data]
    train_y = [y for _, y in train_data]

    weights, biases, means, stds = _fit_softmax(train_X, train_y, epochs=epochs, lr=lr)

    test_X = [x for x, _ in test_data]
    test_y = [y for _, y in test_data]
    test_preds = _predict_batch(test_X, weights, biases, means, stds)
    holdout_metrics = evaluate_predictions(test_y, test_preds)

    accuracy = holdout_metrics["accuracy"]
    trained_at = datetime.now(timezone.utc).isoformat()

    dataset_provenance = {
        "dataset_type": "Calibrated Meteorological Benchmark Dataset (Synthetic Scenario Simulation)",
        "is_synthetic_benchmark": True,
        "sample_count": len(dataset),
        "train_size": len(train_data),
        "test_size": len(test_data),
        "disclaimer": (
            "Model trained on 1,600 calibrated atmospheric threshold scenarios across 4 risk classes "
            "rather than historical labelled disaster loss logs. Outputs serve as advisory triage "
            "support alongside official meteorological alerts."
        ),
    }

    evaluation = {
        "test_accuracy": accuracy,
        "macro_f1": holdout_metrics["macro_f1"],
        "per_class": holdout_metrics["per_class"],
        "confusion_matrix": holdout_metrics["confusion_matrix"],
        "confusion_matrix_labeled": holdout_metrics["confusion_matrix_labeled"],
        "cv_folds": cv_metrics["k"],
        "cv_mean_accuracy": cv_metrics["mean_accuracy"],
        "cv_std_accuracy": cv_metrics["std_accuracy"],
        "cv_mean_macro_f1": cv_metrics["mean_macro_f1"],
        "cv_fold_accuracies": cv_metrics["fold_accuracies"],
        "trained_at": trained_at,
    }

    print(
        f"Training Complete! Holdout Accuracy: {accuracy * 100:.2f}% "
        f"({holdout_metrics['correct']}/{holdout_metrics['total']}), "
        f"Macro F1: {holdout_metrics['macro_f1']:.4f}"
    )
    print(
        f"5-Fold Stratified CV: {cv_metrics['mean_accuracy'] * 100:.2f}% "
        f"+/- {cv_metrics['std_accuracy'] * 100:.2f}% (Macro F1: {cv_metrics['mean_macro_f1']:.4f})"
    )
    for label in CLASSES:
        m_cls = holdout_metrics["per_class"][label]
        print(
            f"  {label:<8} -> P={m_cls['precision']:.3f}, R={m_cls['recall']:.3f}, "
            f"F1={m_cls['f1']:.3f} (n={m_cls['support']})"
        )
    print("4x4 Confusion Matrix (rows=true, cols=pred):")
    for idx, label in enumerate(CLASSES):
        print(f"  {label:<8}: {holdout_metrics['confusion_matrix'][idx]}")
    print(f"Dataset Provenance: {dataset_provenance['dataset_type']}")

    model_artifact = {
        "weights": weights,
        "biases": biases,
        "means": means,
        "stds": stds,
        "feature_names": FEATURE_NAMES,
        "classes": CLASSES,
        "test_accuracy": accuracy,
        "model_type": "Multinomial Softmax Logistic Regression",
        "evaluation": evaluation,
        "dataset_provenance": dataset_provenance,
    }

    with open(MODEL_PATH, "wb") as f:
        pickle.dump(model_artifact, f)

    print(f"Model saved successfully to: {MODEL_PATH}")
    return model_artifact


if __name__ == "__main__":
    train_model()
