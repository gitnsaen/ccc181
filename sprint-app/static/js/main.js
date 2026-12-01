// Double-submit prevention for join form
const joinForm = document.getElementById("join-form");
if (joinForm) {
  joinForm.addEventListener("submit", () => {
    const button = joinForm.querySelector("button[type=submit]");
    button.disabled = true;
    button.textContent = "Getting your ticket…";
  });
}

// Form confirmation for destructive actions
document.querySelectorAll("form[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (!confirm(form.dataset.confirm)) event.preventDefault();
  });
});


// Staff dashboard: open/close a ticket's details by clicking its row.
// The chevron button already toggles via Bootstrap's data-bs-toggle="collapse";
// this makes the whole row a click target too, except for the action buttons.
document.querySelectorAll("tr.ticket-row").forEach((row) => {
  row.addEventListener("click", (event) => {
    if (event.target.closest("form, a, button")) return;
    row.querySelector(".row-toggle").click();
  });

  // Keep the row's "is-open" style (highlight + chevron) in sync with the panel.
  const panel = row.nextElementSibling?.querySelector(".ticket-details");
  if (!panel) return;
  panel.addEventListener("show.bs.collapse", () => {
    row.classList.add("is-open");
    row.querySelector(".row-toggle").setAttribute("aria-label",
      row.querySelector(".row-toggle").getAttribute("aria-label").replace("Show", "Hide"));
  });
  panel.addEventListener("hide.bs.collapse", () => {
    row.classList.remove("is-open");
    row.querySelector(".row-toggle").setAttribute("aria-label",
      row.querySelector(".row-toggle").getAttribute("aria-label").replace("Hide", "Show"));
  });
});
