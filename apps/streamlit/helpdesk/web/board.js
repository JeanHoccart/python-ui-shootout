// Board lanes with HTML5 drag and drop and a keyboard alternative ("Move to"
// select on each card). Streamlit has no drag-and-drop primitive.
//
// data:     {lanes: [{status, label, total, cards: [...]}]}
// triggers: move -> {id, status}    open -> ticket id

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => (
  { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const fmt = (n) => n.toLocaleString("en-US");
const STATUSES = ["open", "pending", "resolved", "closed"];

function ticketHref(id) {
  const url = new URL(window.location.href);
  url.searchParams.set("ticket", id);
  return url.pathname + url.search;
}

function card(c, status) {
  const avatar = c.assignee
    ? `<span class="avatar" style="background:${esc(c.color)}" title="${esc(c.assignee)}">${esc(c.initials)}</span>`
    : `<span class="avatar none" title="Unassigned"></span>`;
  const moves = STATUSES.filter((s) => s !== status)
    .map((s) => `<option value="${s}">${cap(s)}</option>`).join("");
  return `<li class="card" draggable="true" data-id="${c.id}">
    <div class="top"><span class="id">#${c.id}</span><span class="pill ${c.priority}">${cap(c.priority)}</span></div>
    <a href="${esc(ticketHref(c.id))}" data-open="${c.id}">${esc(c.subject)}</a>
    <div class="bottom">${avatar}<span class="cust">${esc(c.customer)}</span>
      <select aria-label="Move #${c.id} to" data-move="${c.id}"><option value="">Move to…</option>${moves}</select>
    </div>
  </li>`;
}

function lane(l) {
  const more = l.total - l.cards.length;
  return `<section class="lane" aria-label="${esc(l.label)}" data-status="${l.status}">
    <header><span class="pill ${l.status}">${esc(l.label)}</span><span class="count">${fmt(l.total)}</span></header>
    <ol class="cards">${l.cards.map((c) => card(c, l.status)).join("")}</ol>
    ${l.cards.length ? "" : '<p class="empty">No tickets here</p>'}
    ${more > 0 ? `<p class="more">+${fmt(more)} more</p>` : ""}
  </section>`;
}

export default function (component) {
  const { parentElement, data } = component;
  let board = parentElement.querySelector(".board");
  if (!board) {
    board = document.createElement("div");
    board.className = "hd board";
    parentElement.appendChild(board);
    const move = (id, status) => {
      const target = board.querySelector(`.lane[data-status="${status}"]`);
      const cardEl = board.querySelector(`.card[data-id="${id}"]`);
      if (!target || !cardEl || cardEl.closest(".lane") === target) return;
      // Move the card at once; Python saves it and redraws from the database.
      const from = cardEl.closest(".lane");
      target.querySelector(".cards").prepend(cardEl);
      for (const [l, d] of [[from, -1], [target, 1]]) {
        const count = l.querySelector(".count");
        count.textContent = fmt(Number(count.textContent.replace(/,/g, "")) + d);
      }
      board.__c.setTriggerValue("move", { id: Number(id), status });
    };
    board.addEventListener("click", (e) => {
      const link = e.target.closest("a[data-open]");
      if (!link || e.ctrlKey || e.metaKey || e.shiftKey || e.button !== 0) return;
      e.preventDefault();
      board.__c.setTriggerValue("open", Number(link.dataset.open));
    });
    board.addEventListener("change", (e) => {
      const sel = e.target.closest("select[data-move]");
      if (sel && sel.value) move(sel.dataset.move, sel.value);
    });
    board.addEventListener("dragstart", (e) => {
      const c = e.target.closest(".card");
      if (!c) return;
      e.dataTransfer.setData("text/plain", c.dataset.id);
      e.dataTransfer.effectAllowed = "move";
      c.classList.add("dragging");
    });
    board.addEventListener("dragend", (e) => e.target.closest?.(".card")?.classList.remove("dragging"));
    board.addEventListener("dragover", (e) => {
      const l = e.target.closest(".lane");
      if (!l) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = "move";
      board.querySelectorAll(".lane.over").forEach((x) => x !== l && x.classList.remove("over"));
      l.classList.add("over");
    });
    board.addEventListener("dragleave", (e) => {
      const l = e.target.closest(".lane");
      if (l && !l.contains(e.relatedTarget)) l.classList.remove("over");
    });
    board.addEventListener("drop", (e) => {
      const l = e.target.closest(".lane");
      if (!l) return;
      e.preventDefault();
      l.classList.remove("over");
      move(e.dataTransfer.getData("text/plain"), l.dataset.status);
    });
  }
  board.__c = component;
  board.innerHTML = data.lanes.map(lane).join("");
}
