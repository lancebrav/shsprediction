const form = document.getElementById("forecastForm");
const mode = document.getElementById("mode");
const schoolSearch = document.getElementById("schoolSearch");
const csv = document.getElementById("csv");
const dropZone = document.getElementById("dropZone");
const results = document.getElementById("results");
const statusText = document.getElementById("status");

let currentRequest = 0;

function clearResult() {
    currentRequest += 1;
    results.hidden = true;
    statusText.textContent = "";
}

function updateFields() {
    const usingSearch = mode.value === "search";

    document.getElementById("searchFields").hidden = !usingSearch;
    document.getElementById("uploadFields").hidden = usingSearch;

    schoolSearch.required = usingSearch;
    csv.required = !usingSearch;
    csv.disabled = usingSearch;
}

mode.addEventListener("change", updateFields);
form.addEventListener("input", clearResult);

form.addEventListener("reset", function () {
    clearResult();
    // The browser restores form defaults after the reset event.
    setTimeout(updateFields, 0);
});

dropZone.addEventListener("dragover", function (event) {
    event.preventDefault();
    dropZone.classList.add("dragging");
});

dropZone.addEventListener("dragleave", function () {
    dropZone.classList.remove("dragging");
});

dropZone.addEventListener("drop", function (event) {
    event.preventDefault();
    dropZone.classList.remove("dragging");
    clearResult();

    const files = event.dataTransfer.files;
    if (files.length !== 1 || !files[0].name.toLowerCase().endsWith(".csv")) {
        csv.value = "";
        statusText.textContent = "Drop one .csv file.";
        return;
    }

    csv.files = files;
});

function seatMessage(total, seats) {
    if (seats === null) return "";
    if (total > seats) return `Estimated seat shortfall: ${total - seats}.`;
    if (total < seats) return `Estimated spare seats: ${seats - total}.`;
    return "Available seats match the forecast exactly.";
}

form.addEventListener("submit", async function (event) {
    event.preventDefault();
    clearResult();
    const requestNumber = currentRequest;
    const data = new FormData(form);

    if (mode.value === "search") {
        const options = Array.from(document.getElementById("schoolList").options);
        const selected = options.find(option => option.value === schoolSearch.value);

        if (!selected) {
            statusText.textContent = "Choose a school from the search suggestions.";
            return;
        }
        data.set("school_id", selected.dataset.id);
    }

    statusText.textContent = "Calculating forecast…";

    try {
        const response = await fetch("/forecast", { method: "POST", body: data });
        const result = await response.json();

        // Ignore a response if the user has already changed the form.
        if (requestNumber !== currentRequest) return;
        if (!response.ok) throw new Error(result.error || "Forecast failed.");

        document.getElementById("schoolYear").textContent =
            `${result.school} | SY ${result.forecast_year}`;
        document.getElementById("source").textContent = `Source: ${result.source}`;
        document.getElementById("total").textContent =
            `${result.baseline.toLocaleString()} students forecast`;
        document.getElementById("seatResult").textContent =
            seatMessage(result.baseline, result.seats);
        document.getElementById("explanation").textContent =
            `The previous-year baseline carries the latest total forward: ` +
            `${result.grade11} Grade 11 + ${result.grade12} Grade 12 = ` +
            `${result.baseline} students. It had the lowest average error ` +
            `in all three years of the Region IV-A backtest.`;

        const comparison = document.getElementById("comparison");
        if (result.linear === null) {
            comparison.textContent =
                "Two consecutive years with complete grade counts are needed for comparison.";
        } else {
            comparison.textContent =
                `Linear Regression: ${result.linear} students. ` +
                `Random Forest: ${result.forest} students.`;
        }

        results.hidden = false;
        statusText.textContent = "";
    } catch (error) {
        if (requestNumber === currentRequest) {
            statusText.textContent = error.message;
        }
    }
});

updateFields();