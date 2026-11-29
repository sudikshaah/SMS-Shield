import pandas as pd
from io import BytesIO, StringIO
import csv

def parse_csv(uploaded_file):
    raw = uploaded_file.read()
    # utf-8-sig handles common CSVs exported with a BOM.
    text = raw.decode("utf-8-sig")
    return pd.read_csv(StringIO(text))

def build_annotated_csv(results):
    output = StringIO()
    writer = csv.DictWriter(output, fieldnames=[
        "original_message", "cleaned_message", "predicted_label",
        "confidence_score", "spam_probability"
    ])
    writer.writeheader()
    for row in results:
        probabilities = row.get("probabilities") or {}
        writer.writerow({
            "original_message": row["original_text"],
            "cleaned_message": row["cleaned_text"],
            "predicted_label": row["label"],
            "confidence_score": row.get("confidence"),
            "spam_probability": probabilities.get("spam"),
        })
    return output.getvalue().encode("utf-8-sig")
