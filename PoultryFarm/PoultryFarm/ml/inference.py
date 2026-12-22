from pathlib import Path
import logging
FEATURES = ['temperature1_c','humidity1_percent','temperature2_c','humidity2_percent','mq135_1_raw','mq135_2_raw','ldr1_raw','ldr2_raw']
MODEL_PATH = Path(__file__).resolve().parent / 'poultry_model.joblib'
_cached = None
_stamp = None
log = logging.getLogger(__name__)
def predict(values):
    global _cached, _stamp
    if not MODEL_PATH.exists(): return 'Not trained', None
    if any(values.get(k) is None for k in FEATURES): return 'Invalid sensor data', None
    try:
        import joblib, pandas as pd
        stamp = MODEL_PATH.stat().st_mtime_ns
        if _cached is None or stamp != _stamp:
            bundle = joblib.load(MODEL_PATH)
            if bundle['features'] != FEATURES: raise ValueError('Model feature mismatch')
            _cached, _stamp = bundle['model'], stamp
        frame = pd.DataFrame([[values[k] for k in FEATURES]],columns=FEATURES)
        probs = _cached.predict_proba(frame)[0]
        i = int(probs.argmax())
        return str(_cached.classes_[i]), float(probs[i])
    except Exception:
        log.exception('Prediction unavailable')
        return 'Model error', None
