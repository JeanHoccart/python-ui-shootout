// Board drag and drop (HTML5) and the Move to select. A move hands {id, status} to Dash with set_props;
// the "board-drop" store is the Input of the server callback that saves the move.
(function () {
    let dragged = null;
    const column = (el) => el?.closest?.(".board-col");

    document.addEventListener("dragstart", (e) => {
        const card = e.target.closest?.(".board-card");
        if (!card) return;
        dragged = card;
        e.dataTransfer.setData("text/plain", card.dataset.ticket);
        e.dataTransfer.effectAllowed = "move";
        requestAnimationFrame(() => card.classList.add("dragging"));
    });
    document.addEventListener("dragend", () => {
        dragged?.classList.remove("dragging");
        dragged = null;
        document.querySelectorAll(".board-col.drop-target").forEach((c) => c.classList.remove("drop-target"));
    });
    document.addEventListener("dragover", (e) => {
        const col = column(e.target);
        if (!col || !dragged) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = "move";
        document.querySelectorAll(".board-col.drop-target").forEach((c) => c !== col && c.classList.remove("drop-target"));
        col.classList.toggle("drop-target", col.dataset.status !== dragged.dataset.status);
    });
    document.addEventListener("drop", (e) => {
        const col = column(e.target);
        if (!col || !dragged) return;
        e.preventDefault();
        col.classList.remove("drop-target");
        if (col.dataset.status === dragged.dataset.status) return;
        const id = Number(e.dataTransfer.getData("text/plain") || dragged.dataset.ticket);
        // React owns the DOM, so the card is only dimmed until the server re-renders the board.
        dragged.classList.add("moving");
        dash_clientside.set_props("board-drop", {data: {id, status: col.dataset.status, at: Date.now()}});
    });

    // Keyboard alternative: the "Move to" select on each card.
    document.addEventListener("change", (e) => {
        const select = e.target.closest?.(".move-select");
        if (!select || !select.value) return;
        select.closest(".board-card")?.classList.add("moving");
        dash_clientside.set_props("board-drop", {data: {id: Number(select.dataset.ticket), status: select.value, at: Date.now()}});
    });
})();
