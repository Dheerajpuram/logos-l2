
import pandas as pd
import numpy as np
import json
import re

def _json_safe(obj):
    """Recursively convert non-JSON-serializable types to safe representations."""
    import numpy as np
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    elif isinstance(obj, (list, tuple, np.ndarray, pd.Index, pd.Series)):
        return [_json_safe(i) for i in (obj.tolist() if hasattr(obj, 'tolist') else obj)]
    elif isinstance(obj, (pd.Timestamp, pd.DatetimeIndex, pd.Period)):
        return str(obj)
    elif isinstance(obj, (np.integer, int)):
        return int(obj)
    elif isinstance(obj, (np.floating, float)):
        return None if (pd.isna(obj) or np.isinf(obj)) else float(obj)
    elif pd.isna(obj) or obj is pd.NaT:
        return None
    elif isinstance(obj, (str, bool, type(None))):
        return obj
    return str(obj)

def test_json_safe():
    print("Testing _json_safe...")
    
    # Test cases
    cases = [
        {"input": pd.Timestamp("2023-01-01"), "expected": "2023-01-01 00:00:00"},
        {"input": np.int64(42), "expected": 42},
        {"input": np.float64(3.14), "expected": 3.14},
        {"input": np.nan, "expected": None},
        {"input": pd.NaT, "expected": None},
        {"input": [1, 2, np.int32(3)], "expected": [1, 2, 3]},
        {"input": {"a": pd.Timestamp("2023-01-01"), "b": np.nan}, "expected": {"a": "2023-01-01 00:00:00", "b": None}},
        {"input": np.array([1.1, 2.2, np.nan]), "expected": [1.1, 2.2, None]},
    ]
    
    for i, case in enumerate(cases):
        result = _json_safe(case["input"])
        assert result == case["expected"], f"Case {i} failed: got {result}, want {case['expected']}"
        # Ensure it's JSON serializable
        json.dumps(result)
    
    print("All _json_safe cases passed!")

def test_result_formatting():
    print("Testing result formatting...")
    
    # Simulate a Series result (e.g., from rolling average)
    dates = pd.to_datetime(["2023-01-01", "2023-01-02", "2023-01-03"])
    s = pd.Series([10.5, 12.0, 11.5], index=dates, name="MA_50")
    s.index.name = "Date"
    
    # This logic matches what's in csv_handler.py
    def format_result(result):
        if isinstance(result, (pd.DataFrame, pd.Series)):
            out = result.head(50)
            if isinstance(out, pd.Series):
                out = out.to_frame()
            out = out.reset_index()
            return _json_safe(out.to_dict(orient='records'))
        return _json_safe(result)

    formatted = format_result(s)
    
    assert isinstance(formatted, list)
    assert len(formatted) == 3
    assert formatted[0]["Date"] == "2023-01-01 00:00:00"
    assert formatted[0]["MA_50"] == 10.5
    
    # Ensure JSON serializable
    json.dumps(formatted)
    
    print("Result formatting passed!")

if __name__ == "__main__":
    test_json_safe()
    test_result_formatting()
