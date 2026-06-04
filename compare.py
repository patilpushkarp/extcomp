import json
import os
import sys

def normalize_value(val):
    if val is None:
        return None
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        val_str = val.strip()
        if val_str.lower() in ("null", "none", ""):
            return None
        if val_str.lower() == "true" or val_str == "1":
            return True
        if val_str.lower() == "false" or val_str == "0":
            return False
        # Handle numeric/currency strings
        cleaned = val_str.replace('$', '').replace(',', '').strip()
        try:
            return float(cleaned)
        except ValueError:
            pass
        return val_str.lower()
    return val

def compare_json(expected_path, extracted_path):
    if not os.path.exists(expected_path):
        print(f"Error: Expected JSON file not found at {expected_path}")
        return
    if not os.path.exists(extracted_path):
        print(f"Error: Extracted JSON file not found at {extracted_path}")
        return

    try:
        with open(expected_path, 'r') as f:
            expected_data = json.load(f)
    except Exception as e:
        print(f"Error reading {expected_path}: {e}")
        return

    try:
        with open(extracted_path, 'r') as f:
            extracted_wrapper = json.load(f)
            extracted_data = extracted_wrapper.get("data", extracted_wrapper)
    except Exception as e:
        print(f"Error reading {extracted_path}: {e}")
        return

    # Load output format to know all standard fields if possible
    schema_keys = []
    if os.path.exists('output_format.json'):
        try:
            with open('output_format.json', 'r') as f:
                schema_keys = list(json.load(f).keys())
        except Exception:
            pass

    # Fallback to union of keys if schema is not available
    all_keys = list(schema_keys) if schema_keys else []
    for key in set(list(expected_data.keys()) + list(extracted_data.keys())):
        if key not in all_keys:
            all_keys.append(key)

    results = []
    total_fields = len(all_keys)
    exact_matches = 0
    semantic_matches = 0
    mismatches = 0
    missing_extracted = 0
    missing_expected = 0
    both_null = 0

    for key in all_keys:
        exp_val = expected_data.get(key)
        ext_val = extracted_data.get(key)

        exp_norm = normalize_value(exp_val)
        ext_norm = normalize_value(ext_val)

        if exp_val == ext_val:
            if exp_val is None:
                status = "Both Null"
                both_null += 1
            else:
                status = "Exact Match"
                exact_matches += 1
        elif exp_norm == ext_norm:
            if exp_norm is None:
                status = "Both Null (Semantic)"
                both_null += 1
            else:
                status = "Semantic Match"
                semantic_matches += 1
        else:
            if exp_norm is None and ext_norm is not None:
                status = "Missing in GT (Extracted exists)"
                missing_expected += 1
            elif exp_norm is not None and ext_norm is None:
                status = "Missing in Extracted (GT exists)"
                missing_extracted += 1
            else:
                status = "Mismatch"
                mismatches += 1

        results.append({
            "Field": key,
            "Expected": exp_val,
            "Extracted": ext_val,
            "Status": status
        })

    # Print summary metrics
    matches = exact_matches + semantic_matches
    match_rate = (matches + both_null) / total_fields * 100 if total_fields else 0

    print("=" * 60)
    print(" JSON COMPARISON SUMMARY ")
    print("=" * 60)
    print(f"Total Fields:          {total_fields}")
    print(f"Exact Matches:         {exact_matches}")
    print(f"Semantic Matches:      {semantic_matches}")
    print(f"Both Null/None:        {both_null}")
    print(f"Mismatches:            {mismatches}")
    print(f"Missing in Extracted:  {missing_extracted}")
    print(f"Missing in Ground Truth:{missing_expected}")
    print(f"Accuracy Rate:         {match_rate:.2f}% (Matches + Both Null / Total)")
    print("=" * 60)

    # Print details table for Mismatches, Semantic Matches, and Missing Fields
    details = [r for r in results if r["Status"] not in ("Exact Match", "Both Null")]
    if details:
        print(f"\n{'Field Name':<38} | {'Ground Truth (test.txt)':<25} | {'Extracted':<25} | {'Status':<15}")
        print("-" * 110)
        for d in details:
            field = d["Field"]
            if len(field) > 36:
                field = field[:33] + "..."
            exp = str(d["Expected"])
            if len(exp) > 23:
                exp = exp[:20] + "..."
            ext = str(d["Extracted"])
            if len(ext) > 23:
                ext = ext[:20] + "..."
            print(f"{field:<38} | {exp:<25} | {ext:<25} | {d['Status']:<15}")
        print("=" * 110)
    else:
        print("\nAll fields matched exactly!")

if __name__ == "__main__":
    expected = "docs/test.txt"
    extracted = "docs/final_extracted_data.json"
    compare_json(expected, extracted)
