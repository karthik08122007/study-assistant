// ── Tab switching ──
const tabs = document.querySelectorAll(".tab");
const sourceInput = document.getElementById("sourceInput");

tabs.forEach(tab => {
  tab.addEventListener("click", () => {
    const target = tab.dataset.tab;

    // Update active tab
    tabs.forEach(t => t.classList.remove("active"));
    tab.classList.add("active");

    // Show/hide panels
    document.querySelectorAll(".tab-panel").forEach(panel => {
      panel.classList.add("hidden");
    });
    const panel = document.getElementById("panel-" + target);
    if (panel) panel.classList.remove("hidden");

    // Update hidden input
    sourceInput.value = target;
  });
});

// ── Word limit slider ──
const slider = document.getElementById("wordSlider");
const display = document.getElementById("wordDisplay");

if (slider && display) {
  const updateSlider = () => {
    display.textContent = slider.value + " words";
    const pct = ((slider.value - slider.min) / (slider.max - slider.min)) * 100;
    slider.style.background =
      `linear-gradient(to right, #5c6bc0 ${pct}%, #e2e8f0 ${pct}%)`;
  };
  slider.addEventListener("input", updateSlider);
  updateSlider(); // init on load
}

// ── Mode card active class on click ──
document.querySelectorAll(".mode-card").forEach(card => {
  card.addEventListener("click", () => {
    document.querySelectorAll(".mode-card").forEach(c => c.classList.remove("active"));
    card.classList.add("active");
  });
});

// ── File upload display ──
const fileInput = document.getElementById("document");
const fileName = document.getElementById("fileName");
const dropZone = document.getElementById("dropZone");

if (fileInput && fileName) {
  fileInput.addEventListener("change", () => {
    fileName.textContent = fileInput.files[0]
      ? "📄 " + fileInput.files[0].name
      : "";
  });
}

// Drag-and-drop
if (dropZone) {
  dropZone.addEventListener("dragover", e => {
    e.preventDefault();
    dropZone.classList.add("drag-over");
  });
  dropZone.addEventListener("dragleave", () => dropZone.classList.remove("drag-over"));
  dropZone.addEventListener("drop", e => {
    e.preventDefault();
    dropZone.classList.remove("drag-over");
    const file = e.dataTransfer.files[0];
    if (file && fileInput) {
      const dt = new DataTransfer();
      dt.items.add(file);
      fileInput.files = dt.files;
      fileName.textContent = "📄 " + file.name;
    }
  });
}

// ── Submit button loading state ──
const form = document.getElementById("mainForm");
const btn = document.getElementById("submitBtn");
const btnText = document.getElementById("btnText");

if (form && btn) {
  form.addEventListener("submit", () => {
    btn.classList.add("loading");
    btn.disabled = true;
    btnText.textContent = "Generating…";
  });
}

// ── Scroll to output on load if present ──
const output = document.getElementById("printArea");
if (output) {
  setTimeout(() => output.scrollIntoView({ behavior: "smooth", block: "start" }), 200);
}
