// Ctrl+K (⌘K on macOS) focuses the search box from anywhere in the app.
// Streamlit's `shortcut=` only exists on buttons, so this tiny listener is the
// one place where component code looks outside its own element: it finds the
// search box by its accessible label.
export default function () {
  const onKey = (e) => {
    if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === "k") {
      const box = document.querySelector('input[aria-label="Search"]');
      if (box) {
        e.preventDefault();
        box.focus();
        box.select();
      }
    }
  };
  document.addEventListener("keydown", onKey);
  return () => document.removeEventListener("keydown", onKey);
}
