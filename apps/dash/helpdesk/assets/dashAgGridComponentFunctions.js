// Cell renderers for the ticket grid (dash-ag-grid custom components).
// They reuse Dash Mantine Components (Badge, Avatar) so the grid matches the rest of the UI.
var dagcomponentfuncs = (window.dashAgGridComponentFunctions = window.dashAgGridComponentFunctions || {});

(function () {
    const h = React.createElement;
    const dmc = () => window.dash_mantine_components;
    const skeleton = (width) => h("span", {className: "cell-skeleton", style: {width}});

    // [[text, isMatch], ...] -> text with <mark> around the search matches
    const highlighted = (parts) =>
        (parts || []).map(([text, match], i) => (match ? h("mark", {key: i}, text) : h(React.Fragment, {key: i}, text)));

    dagcomponentfuncs.SelectCell = function (props) {
        const node = props.node;
        const [checked, setChecked] = React.useState(node.isSelected());
        React.useEffect(() => {
            const sync = () => setChecked(!!node.isSelected());
            sync();
            node.addEventListener("rowSelected", sync);
            return () => node.removeEventListener("rowSelected", sync);
        }, [node]);
        if (!props.data) return null;
        return h("input", {
            type: "checkbox",
            className: "row-check",
            checked: !!checked,
            "aria-label": `Select ticket #${props.data.id}`,
            onChange: (e) => node.setSelected(e.target.checked),
        });
    };

    dagcomponentfuncs.TicketId = function (props) {
        if (!props.data) return skeleton(44);
        return h("span", {className: "ticket-id"}, `#${props.data.id}`);
    };

    // A real link (middle-click opens a new tab); a plain click opens the panel through Dash.
    dagcomponentfuncs.SubjectLink = function (props) {
        if (!props.data) return skeleton("70%");
        const id = props.data.id;
        const params = new URLSearchParams(window.location.search);
        params.set("ticket", id);
        return h("a", {
            className: "subject-link",
            href: `${window.location.pathname}?${params}`,
            onClick: (e) => {
                if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
                e.preventDefault();
                props.setData(id);
            },
        }, highlighted(props.data.subject_hl));
    };

    dagcomponentfuncs.Highlighted = function (props) {
        if (!props.data) return skeleton("60%");
        return h("span", {className: "cell-text"}, highlighted(props.data[`${props.colDef.field}_hl`]));
    };

    dagcomponentfuncs.StatusPill = function (props) {
        if (!props.data) return skeleton(64);
        const s = props.data.status;
        return h(dmc().Badge, {color: props.data.status_color, variant: "light", radius: "xl",
                               leftSection: h("span", {className: `dot dot-${s}`})},
                 s.charAt(0).toUpperCase() + s.slice(1));
    };

    dagcomponentfuncs.PriorityPill = function (props) {
        if (!props.data) return skeleton(56);
        const p = props.data.priority;
        return h(dmc().Badge, {color: props.data.priority_color, variant: props.data.priority_variant, radius: "xl"},
                 p.charAt(0).toUpperCase() + p.slice(1));
    };

    dagcomponentfuncs.Assignee = function (props) {
        if (!props.data) return skeleton(110);
        const name = props.data.assignee;
        if (!name) {
            return h("span", {className: "assignee assignee-none"},
                     h(dmc().Avatar, {size: 24, radius: "xl", variant: "outline", color: "gray"},
                       h("span", {className: "icon", style: {"--icon": "url(/assets/icons/user.svg)", width: 13, height: 13}})),
                     h("span", null, "Unassigned"));
        }
        return h("span", {className: "assignee"},
                 h(dmc().Avatar, {size: 24, radius: "xl", color: props.data.avatar_color}, props.data.initials),
                 h("span", {className: "assignee-name"}, name));
    };

    dagcomponentfuncs.RelativeTime = function (props) {
        if (!props.data) return skeleton(60);
        return h("span", {className: "when", title: props.data.updated_title}, props.data.updated);
    };

    // A board card. Dragging is handled by assets/board.js; the subject opens the panel.
    dagcomponentfuncs.BoardCard = function (props) {
        const t = props.data;
        if (!t) return null;
        const params = new URLSearchParams(window.location.search);
        params.set("ticket", t.id);
        const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
        return h("div", {className: "board-card", draggable: "true", "data-ticket": t.id, "data-status": t.status},
            h("div", {className: "card-top"},
                h("span", {className: "card-id"}, `#${t.id}`),
                h(dmc().Badge, {color: t.priority_color, variant: t.priority_variant, radius: "xl", size: "xs"},
                  cap(t.priority))),
            h("a", {
                className: "card-subject",
                href: `${window.location.pathname}?${params}`,
                draggable: "false",
                onClick: (e) => {
                    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
                    e.preventDefault();
                    props.setData(t.id);
                },
            }, t.subject),
            h("div", {className: "card-bottom"},
                h("span", {className: "card-customer"}, t.customer),
                h("span", {className: "card-actions"},
                    h("span", {title: t.assignee || "Unassigned"},
                        t.assignee
                            ? h(dmc().Avatar, {size: 22, radius: "xl", color: t.avatar_color}, t.initials)
                            : h(dmc().Avatar, {size: 22, radius: "xl", variant: "outline", color: "gray"},
                                h("span", {className: "icon", style: {"--icon": "url(/assets/icons/user.svg)", width: 12, height: 12}}))),
                    h("select", {className: "move-select", "aria-label": `Move ticket #${t.id} to`,
                                 "data-ticket": t.id, value: "", onChange: () => {}},
                        h("option", {value: "", disabled: true}, "Move to…"),
                        t.moves.map((s) => h("option", {key: s, value: s}, cap(s)))))));
    };
})();
