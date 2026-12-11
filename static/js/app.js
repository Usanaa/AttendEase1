/**
 * AttendEase Frontend Application Controller
 * Connects all UI views, modals, filters, charts, reports, and settings to Flask + PostgreSQL APIs.
 */
(function () {
  const API = window.AttendEaseAPI;
  const Charts = window.AttendEaseCharts;

  const DEFAULT_SETTINGS = {
    theme_mode: "dark",
    attendance_threshold: 75,
    default_department: "Computer Science",
    default_semester: 1,
    academic_year: "2026-2027",
    notify_low_attendance: true,
    notify_daily_summary: true,
    notify_email_alerts: false,
  };

  const VIEW_META = {
    dashboard: {
      title: "Faculty Dashboard",
      subtitle: "Real-time academic attendance overview",
    },
    students: {
      title: "Students Directory",
      subtitle: "Add, edit, search, filter, and monitor student attendance",
    },
    subjects: {
      title: "Subjects Management",
      subtitle: "Manage custom subjects by department, semester, and academic year",
    },
    attendance: {
      title: "Mark Daily Attendance",
      subtitle: "Record Present or Absent status per subject, date, department, and semester",
    },
    reports: {
      title: "Attendance Reports & Alerts",
      subtitle: "Subject-wise, student-wise, and threshold analytics",
    },
    settings: {
      title: "Settings & Preferences",
      subtitle: "Manage profile, theme, threshold, academic defaults, and security in PostgreSQL",
    },
  };

  const state = {
    faculty: null,
    settings: { ...DEFAULT_SETTINGS },
    currentView: "dashboard",
    students: [],
    departments: [],
    subjects: [],
    attendanceSheet: [],
    attendanceStatusMap: {},
    activeReportTab: "subject",
    lastReportCsv: { filename: "attendease-report.csv", rows: [] },
    pendingConfirm: null,
  };

  function $(id) {
    return document.getElementById(id);
  }

  function escapeHtml(text) {
    return String(text ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function todayIso() {
    const now = new Date();
    const y = now.getFullYear();
    const m = String(now.getMonth() + 1).padStart(2, "0");
    const d = String(now.getDate()).padStart(2, "0");
    return `${y}-${m}-${d}`;
  }

  function formatThreshold(val) {
    const num = Number(val ?? 75);
    return Number.isInteger(num) ? `${num}` : `${num}`;
  }

  function showToast(message, type = "success") {
    const container = $("toast-container");
    if (!container) return;
    const toast = document.createElement("div");
    toast.className = `toast toast-${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
      toast.remove();
    }, 3600);
  }

  // =================================================================
  // THEME TOGGLE (POSTGRESQL-BACKED WHEN AUTHENTICATED)
  // =================================================================

  function applyTheme(theme) {
    const normalized = theme === "light" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", normalized);
    const labelText = normalized === "dark" ? "Light Mode" : "Dark Mode";
    document.querySelectorAll(".theme-toggle-btn .theme-label").forEach((el) => {
      el.textContent = labelText;
    });
    if ($("settings-theme-select")) {
      $("settings-theme-select").value = normalized;
    }
  }

  async function toggleTheme() {
    const current = document.documentElement.getAttribute("data-theme");
    const nextTheme = current === "dark" ? "light" : "dark";
    applyTheme(nextTheme);

    if (state.faculty) {
      try {
        const res = await API.put("/api/settings", { theme_mode: nextTheme });
        state.settings = { ...state.settings, ...(res.settings || {}) };
        applyTheme(state.settings.theme_mode);
      } catch (err) {
        showToast(err.message || "Could not save theme preference.", "error");
      }
    }
  }

  function initTheme() {
    applyTheme(state.settings.theme_mode || "dark");
    $("auth-theme-toggle")?.addEventListener("click", toggleTheme);
    $("app-theme-toggle")?.addEventListener("click", toggleTheme);
  }

  // =================================================================
  // AUTHENTICATION FLOW
  // =================================================================

  function setAuthTab(mode) {
    const isLogin = mode === "login";
    $("tab-login").classList.toggle("active", isLogin);
    $("tab-register").classList.toggle("active", !isLogin);
    $("login-form").classList.toggle("hidden", !isLogin);
    $("register-form").classList.toggle("hidden", isLogin);
    $("login-error").classList.add("hidden");
    $("register-error").classList.add("hidden");
  }

  function updateFacultyBadge(faculty) {
    const name = faculty?.full_name || "Faculty";
    $("faculty-name").textContent = name;
    $("faculty-dept").textContent = faculty?.department || "Department";
    $("faculty-avatar").textContent = name.trim().charAt(0).toUpperCase() || "F";
  }

  function applySettingsToUi(settings) {
    state.settings = { ...DEFAULT_SETTINGS, ...(settings || {}) };
    applyTheme(state.settings.theme_mode);
    const tLabel = formatThreshold(state.settings.attendance_threshold);
    if ($("low75-tab-btn")) {
      $("low75-tab-btn").textContent = `Below ${tLabel}% Report`;
    }
  }

  function showAuthenticatedShell(faculty, settings) {
    state.faculty = faculty;
    applySettingsToUi(settings);
    $("auth-view").classList.add("hidden");
    $("app-shell").classList.remove("hidden");

    updateFacultyBadge(faculty);

    const todayFormatted = new Date().toLocaleDateString(undefined, {
      weekday: "short",
      month: "short",
      day: "numeric",
      year: "numeric",
    });
    $("header-today-pill").textContent = todayFormatted;
    $("att-date-input").value = todayIso();
    $("att-date-input").max = todayIso();

    switchView("dashboard");
  }

  function showAuthView(hasFaculty = true) {
    state.faculty = null;
    state.settings = { ...DEFAULT_SETTINGS };
    applyTheme("dark");
    $("app-shell").classList.add("hidden");
    $("auth-view").classList.remove("hidden");
    $("first-time-hint").classList.toggle("hidden", hasFaculty);
    if (!hasFaculty) {
      setAuthTab("register");
    } else {
      setAuthTab("login");
    }
  }

  async function bootstrapAuth() {
    try {
      const me = await API.get("/api/auth/me");
      if (me.authenticated && me.faculty) {
        showAuthenticatedShell(me.faculty, me.settings);
      } else {
        showAuthView(me.has_faculty);
      }
    } catch (err) {
      showAuthView(true);
      showToast(err.message || "Unable to connect to backend.", "error");
    }
  }

  function bindAuthEvents() {
    $("tab-login").addEventListener("click", () => setAuthTab("login"));
    $("tab-register").addEventListener("click", () => setAuthTab("register"));

    $("login-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const errBox = $("login-error");
      errBox.classList.add("hidden");
      try {
        const res = await API.post("/api/auth/login", {
          email: $("login-email").value.trim(),
          password: $("login-password").value,
        });
        showToast(`Welcome back, ${res.faculty.full_name}`);
        showAuthenticatedShell(res.faculty, res.settings);
      } catch (err) {
        errBox.textContent = err.message;
        errBox.classList.remove("hidden");
      }
    });

    $("register-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const errBox = $("register-error");
      errBox.classList.add("hidden");
      try {
        const res = await API.post("/api/auth/register", {
          full_name: $("reg-name").value.trim(),
          email: $("reg-email").value.trim(),
          department: $("reg-dept").value.trim(),
          password: $("reg-password").value,
        });
        showToast("Faculty account created! Welcome to AttendEase.");
        showAuthenticatedShell(res.faculty, res.settings);
      } catch (err) {
        errBox.textContent = err.message;
        errBox.classList.remove("hidden");
      }
    });

    $("logout-btn").addEventListener("click", async () => {
      try {
        await API.post("/api/auth/logout");
        showToast("Logged out successfully.");
        showAuthView(true);
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  }

  // =================================================================
  // NAVIGATION & SIDEBAR
  // =================================================================

  function closeMobileSidebar() {
    $("sidebar").classList.remove("open");
    $("sidebar-overlay").classList.add("hidden");
  }

  async function switchView(viewName) {
    state.currentView = viewName;
    closeMobileSidebar();

    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.view === viewName);
    });

    document.querySelectorAll(".view-section").forEach((section) => {
      const isTarget = section.id === `view-${viewName}`;
      section.classList.toggle("hidden", !isTarget);
      section.classList.toggle("active", isTarget);
    });

    const meta = VIEW_META[viewName] || VIEW_META.dashboard;
    $("page-title").textContent = meta.title;
    $("page-subtitle").textContent = meta.subtitle;

    if (viewName === "dashboard") {
      await loadDashboard();
    } else if (viewName === "students") {
      await loadStudents();
    } else if (viewName === "subjects") {
      await loadSubjects();
    } else if (viewName === "attendance") {
      await prepareAttendanceView();
    } else if (viewName === "reports") {
      await prepareReportsView();
    } else if (viewName === "settings") {
      await loadSettingsView();
    }
  }

  function bindNavigation() {
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.view));
    });

    $("sidebar-open-btn").addEventListener("click", () => {
      $("sidebar").classList.add("open");
      $("sidebar-overlay").classList.remove("hidden");
    });

    $("sidebar-close-btn").addEventListener("click", closeMobileSidebar);
    $("sidebar-overlay").addEventListener("click", closeMobileSidebar);

    $("quick-mark-btn").addEventListener("click", () => switchView("attendance"));
    $("jump-low-attendance-btn").addEventListener("click", () => {
      state.activeReportTab = "low75";
      switchView("reports");
    });
  }

  // =================================================================
  // MODALS HELPERS
  // =================================================================

  function openModal(id) {
    $(id)?.classList.remove("hidden");
  }

  function closeModal(id) {
    $(id)?.classList.add("hidden");
  }

  function requestConfirm(title, message, onConfirm) {
    $("confirm-modal-title").textContent = title;
    $("confirm-modal-message").textContent = message;
    state.pendingConfirm = onConfirm;
    openModal("confirm-modal");
  }

  function bindModalEvents() {
    document.querySelectorAll("[data-close-modal]").forEach((btn) => {
      btn.addEventListener("click", () => closeModal(btn.dataset.closeModal));
    });

    document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
      backdrop.addEventListener("click", (e) => {
        if (e.target === backdrop) {
          backdrop.classList.add("hidden");
        }
      });
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        document.querySelectorAll(".modal-backdrop").forEach((m) => m.classList.add("hidden"));
      }
    });

    $("confirm-modal-action").addEventListener("click", async () => {
      const fn = state.pendingConfirm;
      state.pendingConfirm = null;
      closeModal("confirm-modal");
      if (typeof fn === "function") {
        await fn();
      }
    });
  }

  // =================================================================
  // DASHBOARD VIEW
  // =================================================================

  function standingPill(standing) {
    if (standing === "Healthy") {
      return '<span class="status-pill status-success">Healthy</span>';
    }
    if (standing === "Critical") {
      return '<span class="status-pill status-danger">Critical</span>';
    }
    if (standing && standing.startsWith("Below")) {
      return `<span class="status-pill status-warning">${escapeHtml(standing)}</span>`;
    }
    return '<span class="status-pill status-neutral">No Records</span>';
  }

  function renderDashboardLowList(students, threshold) {
    const container = $("dashboard-low-list");
    const tLabel = formatThreshold(threshold);
    if (!students || students.length === 0) {
      Charts.renderEmpty(container, `All tracked students are at or above ${tLabel}% attendance.`);
      return;
    }

    container.innerHTML = `
      <table class="data-table">
        <thead>
          <tr>
            <th>Student</th>
            <th>Roll No</th>
            <th>Attended</th>
            <th>Rate</th>
            <th>Need</th>
          </tr>
        </thead>
        <tbody>
          ${students
            .slice(0, 8)
            .map(
              (s) => `
              <tr>
                <td><strong>${escapeHtml(s.student_name)}</strong></td>
                <td>${escapeHtml(s.roll_number)}</td>
                <td>${s.present_count}/${s.total_classes}</td>
                <td><span class="status-pill status-danger">${s.attendance_percentage}%</span></td>
                <td>+${s.classes_needed} class${s.classes_needed === 1 ? "" : "es"}</td>
              </tr>
            `
            )
            .join("")}
        </tbody>
      </table>
    `;
  }

  function renderDashboardRecent(records) {
    const container = $("dashboard-recent-list");
    if (!records || records.length === 0) {
      Charts.renderEmpty(container, "No attendance entries recorded yet.");
      return;
    }

    container.innerHTML = `
      <table class="data-table">
        <thead>
          <tr>
            <th>Date</th>
            <th>Student</th>
            <th>Roll No</th>
            <th>Subject</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          ${records
            .slice(0, 10)
            .map(
              (r) => `
              <tr>
                <td>${escapeHtml(r.attendance_date)}</td>
                <td><strong>${escapeHtml(r.student_name)}</strong></td>
                <td>${escapeHtml(r.roll_number)}</td>
                <td>${escapeHtml(r.subject_code)} — ${escapeHtml(r.subject_name)}</td>
                <td>
                  <span class="status-pill ${r.status === "Present" ? "status-success" : "status-danger"}">
                    ${escapeHtml(r.status)}
                  </span>
                </td>
              </tr>
            `
            )
            .join("")}
        </tbody>
      </table>
    `;
  }

  async function loadDashboard() {
    try {
      const data = await API.get("/api/dashboard");
      const kpis = data.kpis;
      const threshold = Number(kpis.threshold ?? state.settings.attendance_threshold ?? 75);
      const tLabel = formatThreshold(threshold);

      $("kpi-total-students").textContent = kpis.total_students;
      $("kpi-total-subjects").textContent = kpis.total_subjects;
      $("kpi-today-pct").textContent = `${kpis.today_attendance.percentage}%`;
      $("kpi-today-detail").textContent = `${kpis.today_attendance.present_count}/${kpis.today_attendance.total_marked} present today`;
      $("kpi-avg-pct").textContent = `${kpis.overall_percentage}%`;
      $("kpi-avg-detail").textContent = `${kpis.below_75_count} student${kpis.below_75_count === 1 ? "" : "s"} below ${tLabel}%`;

      $("threshold-badge").textContent = `Threshold: ${tLabel}%`;
      $("dash-low-title").textContent = `Students Below ${tLabel}%`;

      if (state.settings.notify_low_attendance === false) {
        $("low-count-pill").textContent = "Alerts Muted";
        $("low-count-pill").className = "status-pill status-neutral";
      } else {
        $("low-count-pill").textContent = `${kpis.below_75_count} Alert${kpis.below_75_count === 1 ? "" : "s"}`;
        $("low-count-pill").className = kpis.below_75_count > 0 ? "status-pill status-danger" : "status-pill status-success";
      }

      Charts.renderSubjectBarChart($("subject-bar-chart"), data.subject_summaries, threshold);
      renderDashboardLowList(data.low_attendance_students, threshold);
      renderDashboardRecent(data.recent_records);
    } catch (err) {
      if (err.status === 401) return showAuthView(true);
      showToast(err.message, "error");
    }
  }

  // =================================================================
  // STUDENTS VIEW (CRUD + SEARCH & FILTER)
  // =================================================================

  function populateDepartmentSelect(selectEl, departments) {
    if (!selectEl) return;
    const current = selectEl.value || "all";
    const merged = new Set(departments || []);
    if (state.settings?.default_department) {
      merged.add(state.settings.default_department);
    }
    const sorted = [...merged].filter(Boolean).sort();

    selectEl.innerHTML =
      '<option value="all">All Departments</option>' +
      sorted
        .map((d) => `<option value="${escapeHtml(d)}">${escapeHtml(d)}</option>`)
        .join("");
    if ([...selectEl.options].some((o) => o.value === current)) {
      selectEl.value = current;
    }
  }

  function renderStudentsTable(students) {
    const container = $("students-table-container");
    if (!students || students.length === 0) {
      Charts.renderEmpty(container, "No students match your current search or filter.");
      return;
    }

    container.innerHTML = `
      <table class="data-table">
        <thead>
          <tr>
            <th>Roll No</th>
            <th>Student Name</th>
            <th>Department</th>
            <th>Year / Sem</th>
            <th>Attended</th>
            <th>Percentage</th>
            <th>Standing</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          ${students
            .map(
              (s) => `
              <tr>
                <td><strong>${escapeHtml(s.roll_number)}</strong></td>
                <td>${escapeHtml(s.student_name)}</td>
                <td>${escapeHtml(s.department)}</td>
                <td>Year ${escapeHtml(s.year)} &bull; Sem ${escapeHtml(s.semester || 1)}</td>
                <td>${s.present_count}/${s.total_classes}</td>
                <td><strong>${s.attendance_percentage}%</strong></td>
                <td>${standingPill(s.standing)}</td>
                <td>
                  <div class="action-group">
                    <button class="btn btn-soft btn-sm" data-action="student-report" data-id="${s.student_id}" type="button">Report</button>
                    <button class="btn btn-soft btn-sm" data-action="edit-student" data-id="${s.student_id}" type="button">Edit</button>
                    <button class="btn btn-soft-danger btn-sm" data-action="delete-student" data-id="${s.student_id}" type="button">Delete</button>
                  </div>
                </td>
              </tr>
            `
            )
            .join("")}
        </tbody>
      </table>
    `;
  }

  async function loadStudents() {
    try {
      const params = new URLSearchParams({
        search: $("student-search-input").value.trim(),
        department: $("student-dept-filter").value,
        year: $("student-year-filter").value,
        semester: $("student-semester-filter").value,
        status: $("student-status-filter").value,
      });
      const data = await API.get(`/api/students?${params.toString()}`);
      state.students = data.students || [];
      state.departments = data.departments || [];

      populateDepartmentSelect($("student-dept-filter"), state.departments);
      populateDepartmentSelect($("att-dept-filter"), state.departments);
      populateDepartmentSelect($("low75-dept-filter"), state.departments);

      $("students-count-caption").textContent = `Showing ${data.filtered_count} of ${data.total_count} students`;
      renderStudentsTable(state.students);
    } catch (err) {
      if (err.status === 401) return showAuthView(true);
      showToast(err.message, "error");
    }
  }

  function openStudentModal(student = null) {
    $("student-form-error").classList.add("hidden");
    if (student) {
      $("student-modal-title").textContent = "Edit Student";
      $("student-id-input").value = student.student_id;
      $("student-name-input").value = student.student_name;
      $("student-roll-input").value = student.roll_number;
      $("student-dept-input").value = student.department;
      $("student-year-input").value = String(student.year);
      $("student-semester-input").value = String(student.semester || 1);
    } else {
      $("student-modal-title").textContent = "Add Student";
      $("student-form").reset();
      $("student-id-input").value = "";
      $("student-dept-input").value = state.settings.default_department || "Computer Science";
      $("student-year-input").value = "1";
      $("student-semester-input").value = String(state.settings.default_semester || 1);
    }
    openModal("student-modal");
  }

  function bindStudentEvents() {
    $("add-student-btn").addEventListener("click", () => openStudentModal(null));

    let searchTimer = null;
    $("student-search-input").addEventListener("input", () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(loadStudents, 220);
    });
    $("student-dept-filter").addEventListener("change", loadStudents);
    $("student-year-filter").addEventListener("change", loadStudents);
    $("student-semester-filter").addEventListener("change", loadStudents);
    $("student-status-filter").addEventListener("change", loadStudents);

    $("student-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const errBox = $("student-form-error");
      errBox.classList.add("hidden");

      const id = $("student-id-input").value;
      const payload = {
        student_name: $("student-name-input").value.trim(),
        roll_number: $("student-roll-input").value.trim(),
        department: $("student-dept-input").value.trim(),
        year: Number($("student-year-input").value),
        semester: Number($("student-semester-input").value),
      };

      try {
        if (id) {
          await API.put(`/api/students/${id}`, payload);
          showToast("Student updated successfully.");
        } else {
          await API.post("/api/students", payload);
          showToast("Student added successfully.");
        }
        closeModal("student-modal");
        await loadStudents();
      } catch (err) {
        errBox.textContent = err.message;
        errBox.classList.remove("hidden");
      }
    });

    $("students-table-container").addEventListener("click", async (e) => {
      const btn = e.target.closest("button[data-action]");
      if (!btn) return;
      const id = Number(btn.dataset.id);
      const student = state.students.find((s) => s.student_id === id);
      if (!student) return;

      if (btn.dataset.action === "edit-student") {
        openStudentModal(student);
      } else if (btn.dataset.action === "delete-student") {
        requestConfirm(
          "Delete Student",
          `Remove ${student.student_name} (${student.roll_number}) and all their attendance records?`,
          async () => {
            try {
              await API.delete(`/api/students/${id}`);
              showToast("Student deleted.");
              await loadStudents();
            } catch (err) {
              showToast(err.message, "error");
            }
          }
        );
      } else if (btn.dataset.action === "student-report") {
        state.activeReportTab = "student";
        await switchView("reports");
        $("report-student-select").value = String(id);
        await runStudentReport();
      }
    });
  }

  // =================================================================
  // SUBJECTS VIEW (CUSTOM SUBJECT CRUD)
  // =================================================================

  function renderSubjectsGrid(subjects, threshold = 75) {
    const grid = $("subjects-grid");
    if (!subjects || subjects.length === 0) {
      grid.innerHTML = `
        <div class="card-surface panel" style="grid-column: 1 / -1;">
          <div class="empty-state">
            <div class="empty-state-badge">${window.AttendEaseIcons?.subjects || ""}</div>
            <p>No subjects added yet. Click <strong>+ Add Subject</strong> to create your first course.</p>
          </div>
        </div>
      `;
      return;
    }

    grid.innerHTML = subjects
      .map((sub) => {
        const pct = Number(sub.attendance_percentage) || 0;
        const isLow = sub.total_records > 0 && pct < threshold;
        return `
          <article class="subject-card card-surface">
            <div class="subject-card-head">
              <div>
                <span class="subject-code">${escapeHtml(sub.subject_code)}</span>
                <h3>${escapeHtml(sub.subject_name)}</h3>
              </div>
              <span class="status-pill ${isLow ? "status-danger" : "status-success"}">
                ${pct}%
              </span>
            </div>

            <div class="subject-meta-tags">
              <span class="meta-chip">${escapeHtml(sub.department || "General")}</span>
              <span class="meta-chip">Sem ${escapeHtml(sub.semester || 1)}</span>
              <span class="meta-chip">${escapeHtml(sub.academic_year || "2026-2027")}</span>
            </div>

            <div class="progress-track">
              <div class="progress-fill ${isLow ? "low" : ""}" style="width: ${pct}%;"></div>
            </div>

            <div class="subject-stats-row">
              <div>
                <span class="subject-stat-val">${sub.sessions_held}</span>
                <span class="subject-stat-lbl">Sessions</span>
              </div>
              <div>
                <span class="subject-stat-val">${sub.present_count}</span>
                <span class="subject-stat-lbl">Present</span>
              </div>
              <div>
                <span class="subject-stat-val">${sub.students_below_75}</span>
                <span class="subject-stat-lbl">Below ${formatThreshold(threshold)}%</span>
              </div>
            </div>

            <div class="subject-card-actions">
              <button class="btn btn-primary btn-sm" data-sub-action="mark" data-id="${sub.subject_id}" type="button">
                Mark Attendance
              </button>
              <div class="action-group">
                <button class="btn btn-soft btn-sm" data-sub-action="edit" data-id="${sub.subject_id}" type="button">Edit</button>
                <button class="btn btn-soft-danger btn-sm" data-sub-action="delete" data-id="${sub.subject_id}" type="button">Delete</button>
              </div>
            </div>
          </article>
        `;
      })
      .join("");
  }

  async function loadSubjects() {
    try {
      const data = await API.get("/api/subjects");
      state.subjects = data.subjects || [];
      const threshold = Number(data.threshold ?? state.settings.attendance_threshold ?? 75);
      renderSubjectsGrid(state.subjects, threshold);
    } catch (err) {
      if (err.status === 401) return showAuthView(true);
      showToast(err.message, "error");
    }
  }

  function openSubjectModal(subject = null) {
    $("subject-form-error").classList.add("hidden");
    if (subject) {
      $("subject-modal-title").textContent = "Edit Subject";
      $("subject-id-input").value = subject.subject_id;
      $("subject-name-input").value = subject.subject_name;
      $("subject-code-input").value = subject.subject_code;
      $("subject-dept-input").value = subject.department || state.settings.default_department;
      $("subject-semester-input").value = String(subject.semester || 1);
      $("subject-year-input").value = subject.academic_year || state.settings.academic_year;
    } else {
      $("subject-modal-title").textContent = "Add Subject";
      $("subject-form").reset();
      $("subject-id-input").value = "";
      $("subject-dept-input").value = state.settings.default_department || "Computer Science";
      $("subject-semester-input").value = String(state.settings.default_semester || 1);
      $("subject-year-input").value = state.settings.academic_year || "2026-2027";
    }
    openModal("subject-modal");
  }

  function bindSubjectEvents() {
    $("add-subject-btn").addEventListener("click", () => openSubjectModal(null));

    $("subject-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const errBox = $("subject-form-error");
      errBox.classList.add("hidden");

      const id = $("subject-id-input").value;
      const payload = {
        subject_name: $("subject-name-input").value.trim(),
        subject_code: $("subject-code-input").value.trim(),
        department: $("subject-dept-input").value.trim(),
        semester: Number($("subject-semester-input").value),
        academic_year: $("subject-year-input").value.trim(),
      };

      try {
        if (id) {
          await API.put(`/api/subjects/${id}`, payload);
          showToast("Subject updated successfully.");
        } else {
          await API.post("/api/subjects", payload);
          showToast("Subject added successfully.");
        }
        closeModal("subject-modal");
        await loadSubjects();
      } catch (err) {
        errBox.textContent = err.message;
        errBox.classList.remove("hidden");
      }
    });

    $("subjects-grid").addEventListener("click", async (e) => {
      const btn = e.target.closest("button[data-sub-action]");
      if (!btn) return;
      const id = Number(btn.dataset.id);
      const subject = state.subjects.find((s) => s.subject_id === id);
      if (!subject) return;

      if (btn.dataset.subAction === "edit") {
        openSubjectModal(subject);
      } else if (btn.dataset.subAction === "delete") {
        requestConfirm(
          "Delete Subject",
          `Delete ${subject.subject_name} (${subject.subject_code}) and all its attendance records?`,
          async () => {
            try {
              await API.delete(`/api/subjects/${id}`);
              showToast("Subject deleted.");
              await loadSubjects();
            } catch (err) {
              showToast(err.message, "error");
            }
          }
        );
      } else if (btn.dataset.subAction === "mark") {
        await switchView("attendance");
        $("att-subject-select").value = String(id);
        syncAttendanceFiltersToSubject(id);
        await loadAttendanceSheet();
      }
    });
  }

  // =================================================================
  // DAILY ATTENDANCE VIEW
  // =================================================================

  function syncAttendanceFiltersToSubject(subjectId) {
    const subject = state.subjects.find((s) => s.subject_id === Number(subjectId));
    if (!subject) return;

    const deptSelect = $("att-dept-filter");
    const matchingDept = [...deptSelect.options].find(
      (o) => o.value.toLowerCase() === (subject.department || "").toLowerCase()
    );
    deptSelect.value = matchingDept ? matchingDept.value : "all";

    const semSelect = $("att-semester-filter");
    const semVal = String(subject.semester || "all");
    semSelect.value = [...semSelect.options].some((o) => o.value === semVal) ? semVal : "all";
  }

  function updateAttendanceCounters() {
    let present = 0;
    let absent = 0;
    state.attendanceSheet.forEach((student) => {
      const status = state.attendanceStatusMap[student.student_id] || "Present";
      if (status === "Present") present += 1;
      else absent += 1;
    });
    $("att-present-counter").textContent = `Present: ${present}`;
    $("att-absent-counter").textContent = `Absent: ${absent}`;
    $("save-attendance-btn").disabled = state.attendanceSheet.length === 0;
  }

  function renderAttendanceSheet(totalStudentsInDb = 0) {
    const container = $("attendance-sheet-container");
    if (!state.attendanceSheet || state.attendanceSheet.length === 0) {
      if (totalStudentsInDb > 0) {
        container.innerHTML = `
          <div class="empty-state">
            <div class="empty-state-badge">${window.AttendEaseIcons?.students || ""}</div>
            <p>No students match the selected Department / Semester for this subject.</p>
            <button id="inline-show-all-btn" class="btn btn-soft btn-sm" type="button">Show All ${totalStudentsInDb} Student(s)</button>
          </div>
        `;
        $("inline-show-all-btn")?.addEventListener("click", () => {
          $("att-dept-filter").value = "all";
          $("att-semester-filter").value = "all";
          $("att-search-input").value = "";
          loadAttendanceSheet();
        });
      } else {
        Charts.renderEmpty(
          container,
          "No students added yet. Add students on the Students page first."
        );
      }
      updateAttendanceCounters();
      return;
    }

    container.innerHTML = `
      <table class="data-table">
        <thead>
          <tr>
            <th>Roll No</th>
            <th>Student Name</th>
            <th>Department</th>
            <th>Year / Sem</th>
            <th>Mark Status</th>
          </tr>
        </thead>
        <tbody>
          ${state.attendanceSheet
            .map((student) => {
              const status = state.attendanceStatusMap[student.student_id] || "Present";
              return `
                <tr>
                  <td><strong>${escapeHtml(student.roll_number)}</strong></td>
                  <td>${escapeHtml(student.student_name)}</td>
                  <td>${escapeHtml(student.department)}</td>
                  <td>Year ${escapeHtml(student.year)} &bull; Sem ${escapeHtml(student.semester || 1)}</td>
                  <td>
                    <div class="status-toggle-group" role="group" aria-label="Attendance for ${escapeHtml(student.student_name)}">
                      <button type="button"
                              class="status-toggle-btn ${status === "Present" ? "active-present" : ""}"
                              data-att-student="${student.student_id}"
                              data-att-status="Present">Present</button>
                      <button type="button"
                              class="status-toggle-btn ${status === "Absent" ? "active-absent" : ""}"
                              data-att-student="${student.student_id}"
                              data-att-status="Absent">Absent</button>
                    </div>
                  </td>
                </tr>
              `;
            })
            .join("")}
        </tbody>
      </table>
    `;
    updateAttendanceCounters();
  }

  async function loadAttendanceSheet() {
    const subjectId = $("att-subject-select").value;
    const dateVal = $("att-date-input").value || todayIso();
    if (!subjectId) {
      state.attendanceSheet = [];
      state.attendanceStatusMap = {};
      $("att-sheet-title").textContent = "Daily Attendance Roll";
      $("att-sheet-subtitle").textContent = "Select a subject and date to load students.";
      Charts.renderEmpty($("attendance-sheet-container"), "Create or choose a subject above to start marking attendance.");
      updateAttendanceCounters();
      return;
    }

    try {
      const params = new URLSearchParams({
        subject_id: subjectId,
        date: dateVal,
        department: $("att-dept-filter").value,
        semester: $("att-semester-filter").value,
        search: $("att-search-input").value.trim(),
      });
      const data = await API.get(`/api/attendance/sheet?${params.toString()}`);
      state.attendanceSheet = data.students || [];
      state.attendanceStatusMap = {};
      state.attendanceSheet.forEach((s) => {
        state.attendanceStatusMap[s.student_id] = s.status;
      });

      const sub = data.subject;
      $("att-sheet-title").textContent = `${sub.subject_name} (${sub.subject_code})`;
      $("att-sheet-subtitle").textContent = data.has_existing_records
        ? `${sub.department} • Sem ${sub.semester} • Loaded saved attendance for ${data.attendance_date}`
        : `${sub.department} • Sem ${sub.semester} • Marking session for ${data.attendance_date}`;

      renderAttendanceSheet(data.total_students_count || 0);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function prepareAttendanceView() {
    try {
      const [subRes, stuRes] = await Promise.all([
        API.get("/api/subjects"),
        API.get("/api/students"),
      ]);
      state.subjects = subRes.subjects || [];
      const deptSet = new Set(stuRes.departments || []);
      state.subjects.forEach((s) => {
        if (s.department) deptSet.add(s.department);
      });
      state.departments = [...deptSet];

      const select = $("att-subject-select");
      const prev = select.value;
      select.innerHTML =
        '<option value="">Select a subject...</option>' +
        state.subjects
          .map(
            (s) =>
              `<option value="${s.subject_id}">${escapeHtml(s.subject_code)} — ${escapeHtml(s.subject_name)} (${escapeHtml(s.department)} • Sem ${s.semester})</option>`
          )
          .join("");

      populateDepartmentSelect($("att-dept-filter"), state.departments);

      if (prev && [...select.options].some((o) => o.value === prev)) {
        select.value = prev;
      } else if (state.subjects.length > 0) {
        select.value = String(state.subjects[0].subject_id);
        syncAttendanceFiltersToSubject(state.subjects[0].subject_id);
      }

      if (!$("att-date-input").value) {
        $("att-date-input").value = todayIso();
      }

      await loadAttendanceSheet();
    } catch (err) {
      if (err.status === 401) return showAuthView(true);
      showToast(err.message, "error");
    }
  }

  function bindAttendanceEvents() {
    $("att-subject-select").addEventListener("change", () => {
      syncAttendanceFiltersToSubject($("att-subject-select").value);
      loadAttendanceSheet();
    });
    $("att-date-input").addEventListener("change", loadAttendanceSheet);
    $("att-dept-filter").addEventListener("change", loadAttendanceSheet);
    $("att-semester-filter").addEventListener("change", loadAttendanceSheet);

    $("att-show-all-btn").addEventListener("click", () => {
      $("att-dept-filter").value = "all";
      $("att-semester-filter").value = "all";
      $("att-search-input").value = "";
      loadAttendanceSheet();
    });

    let attTimer = null;
    $("att-search-input").addEventListener("input", () => {
      clearTimeout(attTimer);
      attTimer = setTimeout(loadAttendanceSheet, 220);
    });

    $("attendance-sheet-container").addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-att-student]");
      if (!btn) return;
      const sid = Number(btn.dataset.attStudent);
      const status = btn.dataset.attStatus;
      state.attendanceStatusMap[sid] = status;
      renderAttendanceSheet();
    });

    $("mark-all-present-btn").addEventListener("click", () => {
      state.attendanceSheet.forEach((s) => {
        state.attendanceStatusMap[s.student_id] = "Present";
      });
      renderAttendanceSheet();
    });

    $("mark-all-absent-btn").addEventListener("click", () => {
      state.attendanceSheet.forEach((s) => {
        state.attendanceStatusMap[s.student_id] = "Absent";
      });
      renderAttendanceSheet();
    });

    $("save-attendance-btn").addEventListener("click", async () => {
      const subjectId = Number($("att-subject-select").value);
      const attendanceDate = $("att-date-input").value;
      if (!subjectId || state.attendanceSheet.length === 0) return;

      const records = state.attendanceSheet.map((s) => ({
        student_id: s.student_id,
        status: state.attendanceStatusMap[s.student_id] || "Present",
      }));

      try {
        const res = await API.post("/api/attendance/record", {
          subject_id: subjectId,
          attendance_date: attendanceDate,
          records,
        });
        if (state.settings.notify_daily_summary !== false) {
          showToast(`${res.message} (${res.present_count} Present, ${res.absent_count} Absent)`);
        }
        await loadAttendanceSheet();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  }

  // =================================================================
  // REPORTS & BELOW THRESHOLD VIEW
  // =================================================================

  function setActiveReportTab(tabName) {
    state.activeReportTab = tabName;
    document.querySelectorAll(".report-tab").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.reportTab === tabName);
    });
    ["subject", "student", "low75"].forEach((name) => {
      $(`report-panel-${name}`).classList.toggle("hidden", name !== tabName);
    });
  }

  async function runSubjectReport() {
    const subjectId = $("report-subject-select").value;
    const output = $("subject-report-output");
    if (!subjectId) {
      Charts.renderEmpty(output, "Select a subject to generate its attendance report.");
      return;
    }

    try {
      const params = new URLSearchParams();
      if ($("report-subject-start").value) params.set("start_date", $("report-subject-start").value);
      if ($("report-subject-end").value) params.set("end_date", $("report-subject-end").value);

      const query = params.toString() ? `?${params.toString()}` : "";
      const data = await API.get(`/api/reports/subject/${subjectId}${query}`);
      const s = data.summary;
      const tLabel = formatThreshold(data.threshold);

      state.lastReportCsv = {
        filename: `subject-report-${data.subject.subject_code}.csv`,
        rows: [
          ["Roll Number", "Student Name", "Department", "Year", "Semester", "Present", "Absent", "Total", "Percentage", "Standing"],
          ...data.students.map((st) => [
            st.roll_number,
            st.student_name,
            st.department,
            st.year,
            st.semester,
            st.present_count,
            st.absent_count,
            st.total_classes,
            `${st.attendance_percentage}%`,
            st.standing,
          ]),
        ],
      };

      output.innerHTML = `
        <div class="panel-header">
          <div>
            <h2>${escapeHtml(data.subject.subject_name)} (${escapeHtml(data.subject.subject_code)})</h2>
            <p>${escapeHtml(data.subject.department)} &bull; Sem ${escapeHtml(data.subject.semester)} &bull; ${escapeHtml(data.subject.academic_year)}</p>
          </div>
        </div>
        <div class="report-summary-strip">
          <div class="report-stat-box"><span>Sessions Held</span><strong>${s.sessions_held}</strong></div>
          <div class="report-stat-box"><span>Overall Rate</span><strong>${s.attendance_percentage}%</strong></div>
          <div class="report-stat-box"><span>Present / Total</span><strong>${s.present_count}/${s.total_records}</strong></div>
          <div class="report-stat-box"><span>Below ${tLabel}%</span><strong>${s.students_below_75}</strong></div>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>Roll No</th>
                <th>Student</th>
                <th>Department</th>
                <th>Year / Sem</th>
                <th>Present</th>
                <th>Absent</th>
                <th>Total</th>
                <th>Percentage</th>
                <th>Standing</th>
              </tr>
            </thead>
            <tbody>
              ${data.students
                .map(
                  (st) => `
                  <tr>
                    <td><strong>${escapeHtml(st.roll_number)}</strong></td>
                    <td>${escapeHtml(st.student_name)}</td>
                    <td>${escapeHtml(st.department)}</td>
                    <td>Year ${escapeHtml(st.year)} &bull; Sem ${escapeHtml(st.semester)}</td>
                    <td>${st.present_count}</td>
                    <td>${st.absent_count}</td>
                    <td>${st.total_classes}</td>
                    <td><strong>${st.attendance_percentage}%</strong></td>
                    <td>${standingPill(st.standing)}</td>
                  </tr>
                `
                )
                .join("")}
            </tbody>
          </table>
        </div>
      `;
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function runStudentReport() {
    const studentId = $("report-student-select").value;
    const output = $("student-report-output");
    if (!studentId) {
      Charts.renderEmpty(output, "Select a student to generate their individual report.");
      return;
    }

    try {
      const params = new URLSearchParams();
      if ($("report-student-start").value) params.set("start_date", $("report-student-start").value);
      if ($("report-student-end").value) params.set("end_date", $("report-student-end").value);

      const query = params.toString() ? `?${params.toString()}` : "";
      const data = await API.get(`/api/reports/student/${studentId}${query}`);
      const sum = data.summary;
      const tLabel = formatThreshold(data.threshold);

      state.lastReportCsv = {
        filename: `student-report-${data.student.roll_number}.csv`,
        rows: [
          ["Subject Code", "Subject Name", "Department", "Semester", "Present", "Absent", "Total", "Percentage", "Standing"],
          ...data.subjects.map((sub) => [
            sub.subject_code,
            sub.subject_name,
            sub.department,
            sub.semester,
            sub.present_count,
            sub.absent_count,
            sub.total_classes,
            `${sub.attendance_percentage}%`,
            sub.standing,
          ]),
        ],
      };

      output.innerHTML = `
        <div class="panel-header">
          <div>
            <h2>${escapeHtml(data.student.student_name)} (${escapeHtml(data.student.roll_number)})</h2>
            <p>${escapeHtml(data.student.department)} &bull; Year ${escapeHtml(data.student.year)} &bull; Sem ${escapeHtml(data.student.semester)}</p>
          </div>
          ${standingPill(sum.standing)}
        </div>
        <div class="report-summary-strip">
          <div class="report-stat-box"><span>Overall Rate</span><strong>${sum.attendance_percentage}%</strong></div>
          <div class="report-stat-box"><span>Present Classes</span><strong>${sum.present_count}</strong></div>
          <div class="report-stat-box"><span>Absent Classes</span><strong>${sum.absent_count}</strong></div>
          <div class="report-stat-box"><span>To Reach ${tLabel}%</span><strong>${sum.classes_needed > 0 ? `+${sum.classes_needed} classes` : "Eligible"}</strong></div>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>Code</th>
                <th>Subject</th>
                <th>Department / Sem</th>
                <th>Present</th>
                <th>Absent</th>
                <th>Total</th>
                <th>Percentage</th>
                <th>Standing</th>
              </tr>
            </thead>
            <tbody>
              ${data.subjects
                .map(
                  (sub) => `
                  <tr>
                    <td><strong>${escapeHtml(sub.subject_code)}</strong></td>
                    <td>${escapeHtml(sub.subject_name)}</td>
                    <td>${escapeHtml(sub.department)} &bull; Sem ${escapeHtml(sub.semester)}</td>
                    <td>${sub.present_count}</td>
                    <td>${sub.absent_count}</td>
                    <td>${sub.total_classes}</td>
                    <td><strong>${sub.attendance_percentage}%</strong></td>
                    <td>${standingPill(sub.standing)}</td>
                  </tr>
                `
                )
                .join("")}
            </tbody>
          </table>
        </div>
      `;
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function runLow75Report() {
    const output = $("low75-report-output");
    try {
      const params = new URLSearchParams({
        department: $("low75-dept-filter").value,
        year: $("low75-year-filter").value,
        semester: $("low75-semester-filter").value,
      });
      const data = await API.get(`/api/reports/low-attendance?${params.toString()}`);
      const tLabel = formatThreshold(data.threshold);

      state.lastReportCsv = {
        filename: `students-below-${tLabel}.csv`,
        rows: [
          ["Roll Number", "Student Name", "Department", "Year", "Semester", "Present", "Total", "Percentage", "Classes Needed"],
          ...data.students.map((st) => [
            st.roll_number,
            st.student_name,
            st.department,
            st.year,
            st.semester,
            st.present_count,
            st.total_classes,
            `${st.attendance_percentage}%`,
            st.classes_needed,
          ]),
        ],
      };

      if (data.students.length === 0) {
        Charts.renderEmpty(output, `No students are below ${tLabel}% attendance for the selected filters.`);
        return;
      }

      output.innerHTML = `
        <div class="panel-header">
          <div>
            <h2>Students Below ${tLabel}% Attendance</h2>
            <p>${data.count} student(s) require attendance counseling</p>
          </div>
          <span class="status-pill status-danger">${data.count} Below ${tLabel}%</span>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>Roll No</th>
                <th>Student</th>
                <th>Department</th>
                <th>Year / Sem</th>
                <th>Attended</th>
                <th>Percentage</th>
                <th>Status</th>
                <th>Needed for ${tLabel}%</th>
              </tr>
            </thead>
            <tbody>
              ${data.students
                .map(
                  (st) => `
                  <tr>
                    <td><strong>${escapeHtml(st.roll_number)}</strong></td>
                    <td>${escapeHtml(st.student_name)}</td>
                    <td>${escapeHtml(st.department)}</td>
                    <td>Year ${escapeHtml(st.year)} &bull; Sem ${escapeHtml(st.semester)}</td>
                    <td>${st.present_count}/${st.total_classes}</td>
                    <td><strong>${st.attendance_percentage}%</strong></td>
                    <td>${standingPill(st.standing)}</td>
                    <td>+${st.classes_needed} consecutive class${st.classes_needed === 1 ? "" : "es"}</td>
                  </tr>
                `
                )
                .join("")}
            </tbody>
          </table>
        </div>
      `;
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function prepareReportsView() {
    setActiveReportTab(state.activeReportTab);
    try {
      const [subRes, stuRes] = await Promise.all([
        API.get("/api/subjects"),
        API.get("/api/students"),
      ]);
      state.subjects = subRes.subjects || [];
      state.students = stuRes.students || [];
      state.departments = stuRes.departments || [];

      const subSelect = $("report-subject-select");
      const prevSub = subSelect.value;
      subSelect.innerHTML =
        '<option value="">Select Subject...</option>' +
        state.subjects
          .map(
            (s) =>
              `<option value="${s.subject_id}">${escapeHtml(s.subject_code)} — ${escapeHtml(s.subject_name)}</option>`
          )
          .join("");
      if (prevSub && [...subSelect.options].some((o) => o.value === prevSub)) {
        subSelect.value = prevSub;
      } else if (state.subjects.length > 0) {
        subSelect.value = String(state.subjects[0].subject_id);
      }

      const stuSelect = $("report-student-select");
      const prevStu = stuSelect.value;
      stuSelect.innerHTML =
        '<option value="">Select Student...</option>' +
        state.students
          .map(
            (s) =>
              `<option value="${s.student_id}">${escapeHtml(s.roll_number)} — ${escapeHtml(s.student_name)}</option>`
          )
          .join("");
      if (prevStu && [...stuSelect.options].some((o) => o.value === prevStu)) {
        stuSelect.value = prevStu;
      } else if (state.students.length > 0) {
        stuSelect.value = String(state.students[0].student_id);
      }

      populateDepartmentSelect($("low75-dept-filter"), state.departments);

      if (state.activeReportTab === "subject") {
        await runSubjectReport();
      } else if (state.activeReportTab === "student") {
        await runStudentReport();
      } else {
        await runLow75Report();
      }
    } catch (err) {
      if (err.status === 401) return showAuthView(true);
      showToast(err.message, "error");
    }
  }

  function exportCurrentReportCsv() {
    const { filename, rows } = state.lastReportCsv;
    if (!rows || rows.length <= 1) {
      showToast("Generate a report with data before exporting CSV.", "error");
      return;
    }

    const csvContent = rows
      .map((row) =>
        row
          .map((cell) => `"${String(cell ?? "").replace(/"/g, '""')}"`)
          .join(",")
      )
      .join("\n");

    const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
    showToast(`Exported ${filename}`);
  }

  function bindReportEvents() {
    document.querySelectorAll(".report-tab").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const tab = btn.dataset.reportTab;
        setActiveReportTab(tab);
        if (tab === "subject") await runSubjectReport();
        else if (tab === "student") await runStudentReport();
        else await runLow75Report();
      });
    });

    $("run-subject-report-btn").addEventListener("click", runSubjectReport);
    $("run-student-report-btn").addEventListener("click", runStudentReport);
    $("refresh-low75-btn").addEventListener("click", runLow75Report);
    $("low75-dept-filter").addEventListener("change", runLow75Report);
    $("low75-year-filter").addEventListener("change", runLow75Report);
    $("low75-semester-filter").addEventListener("change", runLow75Report);

    $("export-csv-btn").addEventListener("click", exportCurrentReportCsv);
    $("print-report-btn").addEventListener("click", () => window.print());
  }

  // =================================================================
  // SETTINGS VIEW (POSTGRESQL-BACKED)
  // =================================================================

  async function loadSettingsView() {
    try {
      const res = await API.get("/api/settings");
      state.faculty = res.faculty;
      applySettingsToUi(res.settings);
      updateFacultyBadge(res.faculty);

      $("settings-prof-name").value = res.faculty.full_name || "";
      $("settings-prof-email").value = res.faculty.email || "";
      $("settings-prof-dept").value = res.faculty.department || "";

      $("settings-theme-select").value = state.settings.theme_mode || "dark";
      $("settings-threshold-input").value = state.settings.attendance_threshold ?? 75;
      $("settings-dept-input").value = state.settings.default_department || "Computer Science";
      $("settings-semester-select").value = String(state.settings.default_semester || 1);
      $("settings-acad-year-input").value = state.settings.academic_year || "2026-2027";
      $("settings-notify-low").checked = Boolean(state.settings.notify_low_attendance);
      $("settings-notify-daily").checked = Boolean(state.settings.notify_daily_summary);
      $("settings-notify-email").checked = Boolean(state.settings.notify_email_alerts);
    } catch (err) {
      if (err.status === 401) return showAuthView(true);
      showToast(err.message, "error");
    }
  }

  function bindSettingsEvents() {
    $("settings-profile-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const errBox = $("settings-profile-error");
      errBox.classList.add("hidden");
      try {
        const res = await API.put("/api/settings/profile", {
          full_name: $("settings-prof-name").value.trim(),
          email: $("settings-prof-email").value.trim(),
          department: $("settings-prof-dept").value.trim(),
        });
        state.faculty = res.faculty;
        updateFacultyBadge(res.faculty);
        showToast(res.message);
      } catch (err) {
        errBox.textContent = err.message;
        errBox.classList.remove("hidden");
      }
    });

    $("settings-password-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const errBox = $("settings-password-error");
      errBox.classList.add("hidden");
      try {
        const res = await API.put("/api/settings/password", {
          current_password: $("settings-cur-password").value,
          new_password: $("settings-new-password").value,
          confirm_password: $("settings-confirm-password").value,
        });
        $("settings-password-form").reset();
        showToast(res.message);
      } catch (err) {
        errBox.textContent = err.message;
        errBox.classList.remove("hidden");
      }
    });

    $("settings-prefs-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const errBox = $("settings-prefs-error");
      errBox.classList.add("hidden");
      try {
        const res = await API.put("/api/settings", {
          theme_mode: $("settings-theme-select").value,
          attendance_threshold: Number($("settings-threshold-input").value),
          default_department: $("settings-dept-input").value.trim(),
          default_semester: Number($("settings-semester-select").value),
          academic_year: $("settings-acad-year-input").value.trim(),
          notify_low_attendance: $("settings-notify-low").checked,
          notify_daily_summary: $("settings-notify-daily").checked,
          notify_email_alerts: $("settings-notify-email").checked,
        });
        applySettingsToUi(res.settings);
        showToast(res.message);
      } catch (err) {
        errBox.textContent = err.message;
        errBox.classList.remove("hidden");
      }
    });
  }

  // =================================================================
  // INIT
  // =================================================================

  document.addEventListener("DOMContentLoaded", () => {
    initTheme();
    bindAuthEvents();
    bindNavigation();
    bindModalEvents();
    bindStudentEvents();
    bindSubjectEvents();
    bindAttendanceEvents();
    bindReportEvents();
    bindSettingsEvents();
    bootstrapAuth();
  });
})();
