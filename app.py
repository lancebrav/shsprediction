from pathlib import Path
import re

import joblib
import pandas as pd
from flask import Flask, jsonify, render_template, request

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB per upload

project = Path(__file__).parent
linear_model = joblib.load(project / "models" / "linear_regression.joblib")
forest_model = joblib.load(project / "models" / "random_forest.joblib")

required_columns = [
    "school_id", "school_name", "school_year",
    "g11_reported", "g12_reported"
]

history = pd.read_csv(
    project / "data" / "school_history.csv",
    dtype={"school_id": str}
)


latest_year = history["school_year"].max()
schools = (
    history.loc[history["school_year"] == latest_year, ["school_id", "school_name"]]
    .drop_duplicates()
    .sort_values("school_name")
)


def start_year(label):
    """Accept school years written as 2025-26 or 2025-2026."""
    label = str(label).strip().replace("–", "-")
    match = re.fullmatch(r"(\d{4})-(\d{2}|\d{4})", label)

    if not match:
        raise ValueError("Use a school year such as 2025-26 or 2025-2026.")

    first = int(match.group(1))
    ending = match.group(2)
    if ending not in [str(first + 1), str(first + 1)[-2:]]:
        raise ValueError(f"Check the school year {label}.")

    return first


def whole_count(value, label):
    """Read a student or seat count. A blank is different from zero."""
    number = pd.to_numeric(value, errors="coerce")
    if pd.isna(number) or number < 0 or not float(number).is_integer():
        raise ValueError(f"{label} must be a whole number of zero or more.")
    return int(number)


def forecast_school(records, entered_seats):
    missing = [name for name in required_columns if name not in records.columns]
    if missing:
        raise ValueError("Missing CSV columns: " + ", ".join(missing))
    if records.empty:
        raise ValueError("The CSV has a header but no school records.")

    records = records.copy()
    ids = records["school_id"].astype("string").str.strip()
    if ids.isna().any() or ids.eq("").any() or ids.nunique() != 1:
        raise ValueError("Use one school ID throughout the CSV.")

    records["start_year"] = records["school_year"].map(start_year)
    if records["start_year"].duplicated().any():
        raise ValueError("Use one row per school year.")

    records = records.sort_values("start_year")
    latest = records.iloc[-1]
    year = int(latest["start_year"])

    if pd.isna(latest["school_name"]) or not str(latest["school_name"]).strip():
        raise ValueError("The latest row needs a school name.")

    grade11 = whole_count(latest["g11_reported"], "Latest Grade 11 enrollment")
    grade12 = whole_count(latest["g12_reported"], "Latest Grade 12 enrollment")
    baseline = grade11 + grade12

    result = {
        "school": str(latest["school_name"]),
        "forecast_year": f"{year + 1}–{year + 2}",
        "grade11": grade11,
        "grade12": grade12,
        "baseline": baseline,
        "linear": None,
        "forest": None,
        "seats": None
    }

    
    previous_rows = records[records["start_year"] == year - 1]
    if not previous_rows.empty:
        previous = previous_rows.iloc[0]
        if pd.notna(previous["g11_reported"]) and pd.notna(previous["g12_reported"]):
            inputs = pd.DataFrame({
                "g11_last_year": [grade11],
                "g12_last_year": [grade12],
                "g11_two_years_ago": [
                    whole_count(previous["g11_reported"], "Previous Grade 11 enrollment")
                ],
                "g12_two_years_ago": [
                    whole_count(previous["g12_reported"], "Previous Grade 12 enrollment")
                ]
            })
            result["linear"] = round(linear_model.predict(inputs)[0])
            result["forest"] = round(forest_model.predict(inputs)[0])

    seats = entered_seats.strip()
    if not seats:
        seats = latest.get("available_seats_next_year")

    if pd.notna(seats) and str(seats).strip():
        result["seats"] = whole_count(seats, "Available seats")

    return result


@app.get("/")
def home():
    return render_template("index.html", schools=schools.to_dict("records"))


@app.post("/forecast")
def forecast():
    mode = request.form.get("mode")
    try:
        if mode == "search":
            school_id = request.form.get("school_id", "")
            records = history[history["school_id"] == school_id]
            if records.empty:
                raise ValueError("Select a school from the search suggestions.")
            source = "DepEd records"

        elif mode == "upload":
            file = request.files.get("csv")
            if not file or not file.filename:
                raise ValueError("Choose or drop a CSV file first.")

            records = pd.read_csv(file, dtype={"school_id": str}, encoding="utf-8-sig")
            source = "Uploaded CSV"

        else:
            raise ValueError("Choose school search or CSV upload.")

        result = forecast_school(records, request.form.get("seats", ""))
        result["source"] = source
        return jsonify(result)

    except UnicodeDecodeError:
        return jsonify(error="Save the CSV using UTF-8 encoding and upload it again."), 400
    except (ValueError, pd.errors.ParserError) as error:
        return jsonify(error=str(error)), 400


@app.errorhandler(413)
def file_too_large(error):
    return jsonify(error="Choose a CSV smaller than 5 MB."), 413


if __name__ == "__main__":
    app.run(port=5051)