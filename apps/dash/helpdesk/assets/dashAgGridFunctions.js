// Grid theme: AG Grid's Quartz theme fed with Mantine CSS variables,
// so the grid follows the light/dark colour scheme without a second theme.
var dagfuncs = (window.dashAgGridFunctions = window.dashAgGridFunctions || {});

dagfuncs.helpdeskGridTheme = function (agGrid) {
    return agGrid.themeQuartz.withParams({
        backgroundColor: "var(--mantine-color-body)",
        foregroundColor: "var(--mantine-color-text)",
        textColor: "var(--mantine-color-text)",
        headerBackgroundColor: "var(--hd-surface)",
        headerTextColor: "var(--mantine-color-dimmed)",
        borderColor: "var(--mantine-color-default-border)",
        rowHoverColor: "var(--hd-row-hover)",
        selectedRowBackgroundColor: "var(--hd-row-selected)",
        accentColor: "var(--mantine-primary-color-filled)",
        fontFamily: "inherit",
        fontSize: 14,
        headerFontSize: 12,
        headerFontWeight: 600,
        wrapperBorderRadius: 8,
        borderRadius: 6,
        cellHorizontalPadding: 12,
        rowBorder: {color: "var(--mantine-color-default-border)"},
        wrapperBorder: {color: "var(--mantine-color-default-border)"},
    });
};

// Board columns: the grid is only a list of cards, so it stays invisible.
dagfuncs.helpdeskBoardTheme = function (agGrid) {
    return agGrid.themeQuartz.withParams({
        backgroundColor: "transparent",
        foregroundColor: "var(--mantine-color-text)",
        borderColor: "transparent",
        wrapperBorder: false,
        rowBorder: false,
        rowHoverColor: "transparent",
        cellHorizontalPadding: 2,
        fontFamily: "inherit",
        fontSize: 14,
        spacing: 4,
    });
};
