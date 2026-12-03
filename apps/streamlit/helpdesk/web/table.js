// Ticket list as a real <table>: subject links, row checkboxes, <mark> highlights
// and infinite scroll. st.dataframe draws on a canvas, so none of that is possible
// there; this is a Components v2 element (rendered inline, no iframe).
//
// data:     {rows, total, search, selected, loading}
// state:    selected  -> list of ticket ids (drives the bulk bar in Python)
// triggers: open      -> ticket id whose subject was clicked
//           more      -> number of rows shown when the end of the list was reached

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => (
  { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function highlight(text, needle) {
  if (!needle) return esc(text);
  const lower = text.toLowerCase();
  let out = "", at = 0, i;
  while ((i = lower.indexOf(needle, at)) !== -1) {
    out += esc(text.slice(at, i)) + "<mark>" + esc(text.slice(i, i + needle.length)) + "</mark>";
    at = i + needle.length;
  }
  return out + esc(text.slice(at));
}

const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

function ticketHref(id) {
  const url = new URL(window.location.href);
  url.searchParams.set("ticket", id);
  return url.pathname + url.search;
}

function rowHtml(r, needle, selected) {
  const avatar = r.assignee
    ? `<span class="avatar" style="background:${esc(r.color)}" aria-hidden="true">${esc(r.initials)}</span>`
    : `<span class="avatar none" aria-hidden="true"></span>`;
  return `<tr data-id="${r.id}"${selected ? ' class="selected"' : ""}>
    <td class="c-check"><input type="checkbox" aria-label="Select ticket #${r.id}"${selected ? " checked" : ""}></td>
    <td class="c-id mono">#${r.id}</td>
    <td class="c-subject"><a href="${esc(ticketHref(r.id))}" data-open="${r.id}" title="${esc(r.subject)}">${highlight(r.subject, needle)}</a></td>
    <td class="c-customer">${highlight(r.customer, needle)}</td>
    <td class="c-status"><span class="pill ${r.status}">${cap(r.status)}</span></td>
    <td class="c-priority"><span class="pill ${r.priority}">${cap(r.priority)}</span></td>
    <td class="c-assignee"><span class="who">${avatar}<span${r.assignee ? "" : ' class="muted"'}>${esc(r.assignee || "Unassigned")}</span></span></td>
    <td class="c-updated"><time datetime="${esc(r.updated_at)}" title="${esc(r.updated_exact)}">${esc(r.updated)}</time></td>
  </tr>`;
}

const SKELETON = `
  <div class="hd scroller" tabindex="-1">
    <table aria-label="Tickets">
      <thead><tr>
        <th class="c-check"><input type="checkbox" aria-label="Select all loaded tickets" data-all></th>
        <th class="c-id">ID</th><th class="c-subject">Subject</th><th class="c-customer">Customer</th>
        <th class="c-status">Status</th><th class="c-priority">Priority</th>
        <th class="c-assignee">Assignee</th><th class="c-updated">Updated</th>
      </tr></thead>
      <tbody></tbody>
    </table>
    <div class="foot" aria-live="polite"></div>
  </div>`;

export default function (component) {
  const { parentElement, data } = component;
  let root = parentElement.querySelector(".scroller");
  if (!root) {
    const tpl = document.createElement("template");
    tpl.innerHTML = SKELETON;
    root = tpl.content.querySelector(".scroller");
    parentElement.appendChild(root);
    // Listeners are attached once; they read the latest props from root.__c.
    root.addEventListener("click", (e) => {
      const link = e.target.closest("a[data-open]");
      if (!link || e.ctrlKey || e.metaKey || e.shiftKey || e.button !== 0) return;
      e.preventDefault();
      root.__c.setTriggerValue("open", Number(link.dataset.open));
    });
    root.addEventListener("change", (e) => {
      const box = e.target;
      if (box.type !== "checkbox") return;
      const sel = new Set(root.__selected);
      if (box.hasAttribute("data-all")) {
        root.querySelectorAll("tbody tr").forEach((tr) => {
          const id = Number(tr.dataset.id);
          box.checked ? sel.add(id) : sel.delete(id);
        });
      } else {
        const id = Number(box.closest("tr").dataset.id);
        box.checked ? sel.add(id) : sel.delete(id);
        box.closest("tr").classList.toggle("selected", box.checked);
      }
      root.__selected = [...sel];
      root.__c.setStateValue("selected", root.__selected);
    });
    root.__observer = new IntersectionObserver((entries) => {
      if (!entries.some((e) => e.isIntersecting)) return;
      const d = root.__c.data;
      if (d.rows.length < d.total && root.__asked !== d.rows.length) {
        root.__asked = d.rows.length;
        root.__c.setTriggerValue("more", d.rows.length);
      }
    }, { root, rootMargin: "0px 0px 400px 0px" });
  }
  root.__c = component;
  root.__selected = data.selected || [];

  const needle = (data.search || "").trim().toLowerCase();
  const chosen = new Set(root.__selected);
  const tbody = root.querySelector("tbody");
  // Keyed update: rows whose content did not change keep their node (and focus).
  const existing = new Map([...tbody.children].map((tr) => [tr.dataset.id, tr]));
  const tpl = document.createElement("template");
  data.rows.forEach((r, i) => {
    const html = rowHtml(r, needle, chosen.has(r.id));
    let tr = existing.get(String(r.id));
    if (!tr || tr.__html !== html) {
      tpl.innerHTML = html;
      const fresh = tpl.content.firstElementChild;
      fresh.__html = html;
      if (tr) tr.replaceWith(fresh);
      tr = fresh;
    }
    existing.delete(String(r.id));
    if (tbody.children[i] !== tr) tbody.insertBefore(tr, tbody.children[i] || null);
  });
  existing.forEach((tr) => tr.remove());

  const all = root.querySelector("[data-all]");
  all.checked = data.rows.length > 0 && data.rows.every((r) => chosen.has(r.id));
  all.indeterminate = !all.checked && data.rows.some((r) => chosen.has(r.id));

  const foot = root.querySelector(".foot");
  root.__observer.disconnect();
  if (data.rows.length < data.total) {
    foot.innerHTML = '<span class="spinner" aria-hidden="true"></span>Loading more tickets…';
    root.__observer.observe(foot);
  } else {
    foot.textContent = data.total > 50 ? `All ${data.total.toLocaleString("en-US")} tickets loaded` : "";
  }
}
