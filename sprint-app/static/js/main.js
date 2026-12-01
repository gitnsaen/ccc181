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


// Services page: Edit opens the row's inline form. Keep the button's label and
// aria-label in sync with the panel, move focus into the form once it is open,
// and let Cancel or Escape close it and hand focus back to the Edit button.
document.querySelectorAll(".service-edit").forEach((panel) => {
  const toggle = panel.closest("tr")?.querySelector(".edit-toggle");
  if (!toggle) return;
  const label = toggle.querySelector(".edit-toggle__label");
  const serviceName = toggle.dataset.serviceName || "";

  const close = () => {
    bootstrap.Collapse.getOrCreateInstance(panel, { toggle: false }).hide();
    toggle.focus();
  };

  panel.addEventListener("show.bs.collapse", () => {
    if (label) label.textContent = "Close";
    toggle.setAttribute("aria-label", `Close edit form for service ${serviceName}`);
  });
  panel.addEventListener("shown.bs.collapse", () => {
    panel.querySelector("input")?.focus();
  });
  panel.addEventListener("hide.bs.collapse", () => {
    if (label) label.textContent = "Edit";
    toggle.setAttribute("aria-label", `Edit service ${serviceName}`);
  });

  panel.querySelectorAll("[data-hide-target]").forEach((button) => {
    button.addEventListener("click", close);
  });
  panel.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      close();
    }
  });
});

const header = document.querySelector(".site-header");

window.addEventListener("scroll", () => {
  if (window.scrollY > 0) {
    header.classList.add("scrolled");
  } else {
    header.classList.remove("scrolled");
  }
});
