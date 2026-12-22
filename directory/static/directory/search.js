const form = document.querySelector("#search-form");
const input = document.querySelector("#search");
const results = document.querySelector("#results");
const error = document.querySelector("#search-error");
let timer;
let controller;

async function search() {
    clearTimeout(timer);
    if (controller) controller.abort();
    const activeController = new AbortController();
    controller = activeController;
    const url = new URL(window.location.href);
    const query = input.value.trim();
    if (query) url.searchParams.set("q", query);
    else url.searchParams.delete("q");
    results.setAttribute("aria-busy", "true");
    error.hidden = true;
    try {
        const response = await fetch(url, { signal: activeController.signal });
        if (!response.ok) throw new Error(`Search failed (${response.status}).`);
        const document = new DOMParser().parseFromString(await response.text(), "text/html");
        const updatedResults = document.querySelector("#results");
        if (!updatedResults) throw new Error("The server returned invalid search results.");
        if (activeController.signal.aborted) return;
        results.innerHTML = updatedResults.innerHTML;
        window.history.replaceState(null, "", url);
    } catch (failure) {
        if (failure.name !== "AbortError") {
            error.textContent = "Search could not be completed. Please try again.";
            error.hidden = false;
        }
    } finally {
        if (controller === activeController) results.removeAttribute("aria-busy");
    }
}

input.addEventListener("input", () => {
    clearTimeout(timer);
    if (controller) controller.abort();
    timer = setTimeout(search, 250);
});
form.addEventListener("submit", (event) => {
    event.preventDefault();
    search();
});
