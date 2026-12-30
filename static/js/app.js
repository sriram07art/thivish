/**
 * ScholarAdmin — Client-side interactive helpers
 * Supports password visibility toggling, client-side validation hints,
 * student modals, attendance date checks, and live marks calculation.
 */

function togglePasswordVisibility(inputId, iconId) {
  const input = document.getElementById(inputId);
  const icon = document.getElementById(iconId);
  if (!input || !icon) return;

  if (input.type === "password") {
    input.type = "text";
    icon.className = "bi bi-eye-slash";
  } else {
    input.type = "password";
    icon.className = "bi bi-eye";
  }
}

document.addEventListener("DOMContentLoaded", function () {
  // Login form client-side empty check (server still validates independently)
  const loginForm = document.getElementById("login-form");
  if (loginForm) {
    loginForm.addEventListener("submit", function (event) {
      const userEl = document.getElementById("username");
      const passEl = document.getElementById("password");
      const userErr = document.getElementById("username-client-error");
      const passErr = document.getElementById("password-client-error");
      let valid = true;

      if (userEl && userErr) {
        const emptyUser = userEl.value.trim() === "";
        userErr.classList.toggle("d-none", !emptyUser);
        userEl.classList.toggle("is-invalid", emptyUser);
        if (emptyUser) valid = false;
      }
      if (passEl && passErr) {
        const emptyPass = passEl.value === "";
        passErr.classList.toggle("d-none", !emptyPass);
        passEl.classList.toggle("is-invalid", emptyPass);
        if (emptyPass) valid = false;
      }
      if (!valid) {
        event.preventDefault();
      }
    });
  }

  // Live marks recalculation on Marks & Results page
  const marksTableBody = document.getElementById("marks-tbody");
  if (marksTableBody) {
    bindMarksHandlers();
    recalculateMarksSummary();
  }

  // Attendance future-date guard
  const attDateInput = document.getElementById("att-date");
  if (attDateInput) {
    const validateAttDate = function () {
      const maxDate = attDateInput.getAttribute("max");
      const errBanner = document.getElementById("att-date-client-error");
      if (!errBanner || !maxDate) return true;
      const isFuture = attDateInput.value && attDateInput.value > maxDate;
      errBanner.classList.toggle("d-none", !isFuture);
      attDateInput.classList.toggle("is-invalid", isFuture);
      return !isFuture;
    };
    attDateInput.addEventListener("change", validateAttDate);

    const attForm = document.getElementById("attendance-save-form");
    if (attForm) {
      attForm.addEventListener("submit", function (event) {
        if (!validateAttDate()) {
          event.preventDefault();
        }
      });
    }
  }
});

function bindMarksHandlers() {
  const tbody = document.getElementById("marks-tbody");
  if (!tbody) return;

  tbody.addEventListener("input", function (event) {
    if (event.target.classList.contains("mark-input")) {
      recalculateMarksSummary();
    }
  });

  tbody.addEventListener("click", function (event) {
    const removeBtn = event.target.closest(".remove-subject-btn");
    if (removeBtn) {
      const rows = tbody.querySelectorAll("tr.mark-row");
      if (rows.length > 1) {
        removeBtn.closest("tr.mark-row").remove();
        recalculateMarksSummary();
      }
    }
  });

  const addSubjectBtn = document.getElementById("add-subject-row-btn");
  if (addSubjectBtn) {
    addSubjectBtn.addEventListener("click", function () {
      const row = document.createElement("tr");
      row.className = "mark-row";
      row.innerHTML = `
        <td>
          <input type="text" name="subject[]" required maxlength="120"
            placeholder="e.g. Algorithms & Complexity"
            class="form-control subject-input">
        </td>
        <td>
          <input type="number" name="marks_obtained[]" min="0" max="100" step="0.5" required
            placeholder="0 - 100"
            class="form-control mark-input tabular-nums" style="max-width: 130px;">
        </td>
        <td class="status-cell">
          <span class="badge bg-light text-secondary border">Pending</span>
        </td>
        <td class="text-end">
          <button type="button" class="btn btn-sm btn-sa-outline text-danger remove-subject-btn" title="Remove row">
            <i class="bi bi-trash3"></i>
          </button>
        </td>
      `;
      tbody.appendChild(row);
      recalculateMarksSummary();
    });
  }
}

function recalculateMarksSummary() {
  const rows = Array.from(document.querySelectorAll("#marks-tbody tr.mark-row"));
  const totalEl = document.getElementById("live-total-marks");
  const avgEl = document.getElementById("live-avg-marks");
  const badgeEl = document.getElementById("live-overall-badge");
  const errorEl = document.getElementById("marks-client-error");

  if (!totalEl || !avgEl || !badgeEl) return;

  let total = 0;
  let validCount = 0;
  let hasInvalid = false;
  let allPass = true;

  rows.forEach(function (row) {
    const inp = row.querySelector(".mark-input");
    const statusCell = row.querySelector(".status-cell");
    if (!inp || !statusCell) return;

    const raw = inp.value.trim();
    if (raw === "") {
      inp.classList.remove("is-invalid");
      statusCell.innerHTML = '<span class="badge bg-light text-secondary border">Pending</span>';
      allPass = false;
      return;
    }

    const num = Number(raw);
    if (Number.isNaN(num) || num < 0 || num > 100) {
      hasInvalid = true;
      allPass = false;
      inp.classList.add("is-invalid");
      statusCell.innerHTML = '<span class="sa-badge-danger"><i class="bi bi-exclamation-circle-fill"></i> Invalid</span>';
    } else {
      inp.classList.remove("is-invalid");
      total += num;
      validCount += 1;
      if (num >= 40) {
        statusCell.innerHTML = '<span class="sa-badge-success"><i class="bi bi-check-circle-fill"></i> Pass</span>';
      } else {
        allPass = false;
        statusCell.innerHTML = '<span class="sa-badge-danger"><i class="bi bi-x-circle-fill"></i> Fail</span>';
      }
    }
  });

  if (errorEl) {
    errorEl.classList.toggle("d-none", !hasInvalid);
  }

  if (validCount === 0 || hasInvalid) {
    totalEl.textContent = validCount > 0 ? `${Number(total.toFixed(1))} / ${validCount * 100}` : "0 / 0";
    avgEl.textContent = "N/A";
    badgeEl.className = "badge bg-light text-secondary border px-3 py-2";
    badgeEl.innerHTML = "Pending";
    return;
  }

  const maxTotal = validCount * 100;
  const avg = (total / validCount).toFixed(1);
  totalEl.textContent = `${Number(total.toFixed(1))} / ${maxTotal}`;
  avgEl.textContent = `${avg}%`;

  if (allPass) {
    badgeEl.className = "sa-badge-solid-success";
    badgeEl.innerHTML = '<i class="bi bi-check-circle-fill"></i> Pass';
  } else {
    badgeEl.className = "sa-badge-solid-danger";
    badgeEl.innerHTML = '<i class="bi bi-x-circle-fill"></i> Fail';
  }
}
