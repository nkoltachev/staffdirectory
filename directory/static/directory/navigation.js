document.addEventListener("click", (event) => {
    const row = event.target.closest("tr[data-href]");
    if (!row || event.button !== 0 || event.ctrlKey || event.metaKey ||
        event.shiftKey || event.altKey ||
        event.target.closest("a, button, input, select, textarea") ||
        window.getSelection().toString()) return;
    window.location.assign(row.dataset.href);
});
