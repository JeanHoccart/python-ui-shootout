// Keyboard shortcuts Dash has no component for:
//   Ctrl+K / Cmd+K  focus the search box
//   Escape          close the ticket panel (unless a dialog or a dropdown is open)
//   Ctrl+Enter      send the reply
window.addEventListener("keydown", (e) => {
    const mod = e.ctrlKey || e.metaKey;
    if (mod && e.key.toLowerCase() === "k") {
        const box = document.getElementById("search");
        if (box) {
            e.preventDefault();
            box.focus();
            box.select();
        }
        return;
    }
    if (mod && e.key === "Enter" && e.target.id === "panel-reply") {
        e.preventDefault();
        document.getElementById("panel-send")?.click();
        return;
    }
    if (e.key === "Escape") {
        const busy = document.querySelector(".mantine-Modal-content, .mantine-Combobox-dropdown, .mantine-Menu-dropdown")
            || e.target.closest?.("[aria-expanded=true]");
        const close = document.getElementById("panel-close");
        if (!busy && close && !document.getElementById("panel").hidden) {
            close.click();
        }
    }
}, true);
