"use strict";

const main = document.getElementById("main");
const nav = document.getElementById("nav");
const account = document.getElementById("account");
const notice = document.getElementById("notice");
let state = null;
let generation = 0;
let noticeTimer;

const html = (value) => String(value ?? "").replace(/[&<>"']/g, ch => ({
  "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"
})[ch]);
const percent = (value, total) => total ? `${Math.round(100 * value / total)}%` : "—";
const dayLabel = day => new Date(`${day}T12:00:00`).toLocaleDateString("en-GB", {day:"numeric", month:"short", year:"numeric"});
const sum = (rows, key) => rows.reduce((total, row) => total + (row[key] ?? 0), 0);
const course = id => state.courses.find(c => c.id === id);
const isAdmin = () => state?.user.role === "admin";

async function api(path, method="GET", body) {
  const options = {method, headers:{"X-Portal-Request":"1"}};
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(`/api/${path}`, options);
  const result = await response.json();
  if (!response.ok) {
    if (response.status === 401 && state) {
      state = null;
      generation++;
      renderLogin();
    }
    const detail = Array.isArray(result.detail) ? result.detail.map(item => {
      const field = item.loc?.slice(1).join(" ") || "Record";
      return `${field}: ${item.msg.replace(/^Value error, /, "")}`;
    }).join(" ") : result.detail;
    const err = new Error(detail || "The request could not be completed.");
    err.status = response.status;
    throw err;
  }
  return result;
}

function announce(message) {
  clearTimeout(noticeTimer);
  notice.textContent = message;
  noticeTimer = setTimeout(() => { notice.textContent = ""; }, 3500);
}

const navLink = (id, title, active) => `<a href="#${id}" ${active ? 'aria-current="page"' : ""}>${title}</a>`;
const metric = (label, value, caption) => `<div class="metric"><span class="label">${label}</span><b>${value}</b><small>${caption}</small></div>`;
const intro = (context, title, detail="", action="") => `<div class="intro"><div><span class="kicker">${context}</span><h1>${title}</h1>${detail ? `<p>${detail}</p>` : ""}</div>${action}</div>`;
const panel = (title, content, action="") => `<section class="panel"><div class="panel-title"><h2>${title}</h2>${action}</div>${content}</section>`;
const field = (label, control) => `<label class="field">${label}${control}</label>`;
const formError = '<p class="error" role="alert"></p>';
const courseSelect = () => `<select name="course_id">${state.courses.map(c => `<option value="${c.id}">${html(c.code)} · ${html(c.name)}</option>`).join("")}</select>`;
const presentBadge = value => `<span class="pill ${value ? "" : "absent"}">${value ? "Present" : "Absent"}</span>`;

function table(headers, rows, empty) {
  if (!rows.length) return `<p class="empty">${empty}</p>`;
  return `<div class="table-scroll"><table><thead><tr>${headers.map(h => `<th scope="col">${h}</th>`).join("")}</tr></thead><tbody>${rows.map(row => `<tr>${row.map(cell => `<td>${cell}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}

function bindForm(id, save) {
  const form = document.getElementById(id);
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const button = form.querySelector("button[type=submit]");
    const error = form.querySelector(".error");
    button.disabled = true;
    error.textContent = "";
    try {
      await save(Object.fromEntries(new FormData(form)));
    } catch (err) {
      error.textContent = err.message;
    } finally {
      button.disabled = false;
    }
  });
}

function renderLogin() {
  nav.innerHTML = "";
  account.innerHTML = "";
  document.title = "Sign in · Campusfolio";
  main.innerHTML = `<section class="login"><div class="signin"><h1>Campus sign in</h1><p>Use your student or administrator account to open your workspace.</p><form id="login" class="stack">
    ${field("Account ID", '<input name="username" maxlength="40" autocomplete="username" required>')}
    ${field("Password", '<input name="password" type="password" maxlength="128" autocomplete="current-password" required>')}
    ${formError}<button class="primary" type="submit">Sign in <span aria-hidden="true">→</span></button></form></div>
    <div class="art" aria-hidden="true"><div class="book"><span>Academic<br>records</span></div></div></section>`;
  bindForm("login", async values => {
    await api("login", "POST", values);
    history.replaceState(null, "", "#overview");
    await loadWorkspace();
  });
}

function header(section) {
  const tabs = isAdmin() ? [["overview","Overview"],["students","Students"]] :
    [["overview","Overview"],["attendance","Attendance"],["marks","Marks"]];
  nav.innerHTML = tabs.map(([key,label]) => navLink(key, label, key === section)).join("");
  account.innerHTML = `<span class="identity">${html(state.user.username)}</span><button type="button" class="signout" id="logout">Sign out</button>`;
  document.getElementById("logout").onclick = async () => {
    try {
      await api("logout", "POST");
      generation++;
      state = null;
      history.replaceState(null, "", location.pathname);
      notice.textContent = "";
      renderLogin();
    } catch (err) { announce(err.message); }
  };
}

function directory(rows) {
  return table(["Student", "Roll number", "Attendance", "Marks"], rows.map(s => [
    `<a href="#student/${s.id}/attendance">${html(s.name)}</a>`, html(s.username),
    percent(s.present,s.classes), percent(s.earned,s.possible)
  ]), "No students match this list.");
}

function adminOverview() {
  const students = state.students;
  const classes = sum(students,"classes");
  main.innerHTML = intro("Administrator workspace","Academic overview",dayLabel(state.today),'<a class="button" href="#new">Add student</a>') +
    `<div class="metrics">${metric("Students",students.length,"Student accounts")}${metric("Attendance",percent(sum(students,"present"),classes),"Across recorded classes")}${metric("Courses",state.courses.length,"In the register")}</div>` +
    panel("Student records",directory(students.slice(0,5)),'<a class="back" href="#students">View directory →</a>');
}

function adminDirectory() {
  main.innerHTML = intro("Administrator workspace","Student directory","Select a student to view or update their records.",'<a class="button" href="#new">Add student</a>') +
    panel("Students",'<div id="directory"></div>','<input class="search" id="search" type="search" aria-label="Search by name or roll number" placeholder="Search name or roll number">');
  const results = document.getElementById("directory");
  results.innerHTML = directory(state.students);
  document.getElementById("search").oninput = event => {
    const search = event.target.value.trim().toLowerCase();
    results.innerHTML = directory(state.students.filter(s => `${s.name} ${s.username}`.toLowerCase().includes(search)));
  };
}

function addStudent() {
  main.innerHTML = '<a class="back" href="#students">← Student directory</a>' + intro("Administrator workspace","Add student","The student will use their roll number and the password you set to sign in.") +
    panel("Account details",`<form id="student-form" class="stack">
    ${field("Full name",'<input name="name" maxlength="80" required>')}
    ${field("Roll number",'<input name="username" maxlength="40" pattern="[A-Za-z0-9][A-Za-z0-9._\\-]{0,39}" autocomplete="off" required>')}
    ${field("Initial password (10–128 characters)",'<input type="password" name="password" minlength="10" maxlength="128" autocomplete="new-password" required>')}
    ${formError}<div><button class="primary" type="submit">Create student</button></div></form>`);
  bindForm("student-form", async values => {
    const result = await api("students", "POST", values);
    state = await api("workspace");
    location.hash = `student/${result.id}/attendance`;
    announce("Student account created.");
  });
}

function studentOverview() {
  const {student, attendance, marks} = state.records;
  const rows = state.courses.map(c => {
    const sessions = attendance.filter(a => a.course_id === c.id);
    const assessments = marks.filter(m => m.course_id === c.id);
    const present = sum(sessions, "present");
    const progress = sessions.length ? `<progress aria-label="${html(c.name)} attendance" value="${present}" max="${sessions.length}"></progress>` : "";
    return [html(c.name), html(c.code), progress + percent(present,sessions.length), percent(sum(assessments,"score"),sum(assessments,"maximum"))];
  });
  main.innerHTML = intro("Student workspace","Academic overview", `${html(student.name)} · ${html(student.username)}`) +
    `<div class="metrics">${metric("Attendance",percent(sum(attendance,"present"),attendance.length),`${sum(attendance,"present")} of ${attendance.length} classes`)}${metric("Marks",percent(sum(marks,"score"),sum(marks,"maximum")),`${sum(marks,"score")} of ${sum(marks,"maximum")} points`)}${metric("Courses",state.courses.length,"In your register")}</div>` +
    panel("Course summary",table(["Course","Code","Attendance","Marks"],rows,"No courses are available."));
}

function recordPage(data, tab, editing) {
  const att = tab === "attendance";
  const title = att ? "Attendance" : "Marks";
  const student = data.student;
  const rows = att ? data.attendance : data.marks;
  const headings = att ? ["Class date","Course","Status"] : ["Assessment","Course","Marks earned","Percentage"];
  const cells = rows.map((r, index) => {
    const subject = html(course(r.course_id).name);
    const row = att ? [dayLabel(r.day),subject,presentBadge(r.present)] :
      [html(r.assessment),subject,`${r.score} / ${r.maximum}`,percent(r.score,r.maximum)];
    if (editing) row.push(`<button class="text-btn edit" type="button" data-row="${index}">Edit</button>`);
    return row;
  });
  let content;
  if (editing) {
    headings.push("Action");
    const prefix = `student/${student.id}/`;
    content = '<a class="back" href="#students">← Student directory</a>' + intro("Student record",html(student.name),html(student.username)) +
      `<div class="tabs" aria-label="Record type">${navLink(prefix+"attendance","Attendance",att)}${navLink(prefix+"marks","Marks",!att)}</div>`;
    const inputs = att ? field("Class date",`<input type="date" name="day" required max="${state.today}" value="${state.today}">`) +
      field("Status",'<select name="status"><option>Present</option><option>Absent</option></select>') :
      field("Assessment",'<input name="assessment" maxlength="60" required>') + field("Marks earned",'<input name="score" type="number" min="0" max="10000" required>') +
      field("Maximum marks",'<input name="maximum" type="number" min="1" max="10000" required>');
    content += panel(att ? "Record attendance" : "Record marks",`<form id="record-form"><div class="record-form">${field("Course",courseSelect())}${inputs}<button type="submit" class="primary">Save ${tab}</button></div>${formError}</form>`);
  } else {
    content = intro("Student workspace",title,`${html(student.name)} · ${html(student.username)}`);
  }
  main.innerHTML = content + panel(att ? "Class register" : "Assessment results",table(headings,cells,att ? "No attendance has been recorded yet." : "No marks have been recorded yet."));
  if (!editing) return;
  const form = document.getElementById("record-form");
  for (const button of main.querySelectorAll("button.edit")) {
    button.onclick = () => {
      const row = rows[Number(button.dataset.row)];
      for (const key of att ? ["course_id","day"] : ["course_id","assessment","score","maximum"]) form.elements[key].value = row[key];
      if (att) form.elements.status.value = row.present ? "Present" : "Absent";
      form.elements[att ? "status" : "score"].focus();
    };
  }
  bindForm("record-form", async values => {
    values.course_id = Number(values.course_id);
    if (!att) {
      values.score = Number(values.score);
      values.maximum = Number(values.maximum);
    }
    await api(`students/${student.id}/${tab}`, "PUT", values);
    await loadWorkspace();
    announce(att ? "Attendance saved." : "Marks saved.");
  });
}

async function route() {
  if (!state) return;
  const version = ++generation;
  const parts = location.hash.slice(1).split("/");
  const page = parts[0] || "overview";
  const section = isAdmin() && ["student","new","students"].includes(page) ? "students" : page;
  header(section);
  try {
    if (isAdmin() && page === "students") adminDirectory();
    else if (isAdmin() && page === "new") addStudent();
    else if (isAdmin() && page === "student" && /^\d+$/.test(parts[1])) {
      main.innerHTML = "<p>Loading student record…</p>";
      const data = await api(`students/${parts[1]}`);
      if (version !== generation) return;
      recordPage(data,parts[2] === "marks" ? "marks" : "attendance",true);
    } else if (!isAdmin() && ["attendance","marks"].includes(page)) recordPage(state.records,page,false);
    else {
      header("overview");
      if (isAdmin()) adminOverview(); else studentOverview();
    }
    document.title = `${main.querySelector("h1").textContent} · Campusfolio`;
  } catch (err) {
    if (version === generation && state) main.innerHTML = `<p role="alert">${html(err.message)}</p><a href="#overview">Return to overview</a>`;
  }
}

async function loadWorkspace() {
  try {
    state = await api("workspace");
    await route();
  } catch (err) {
    if (err.status === 401) renderLogin();
    else {
      main.innerHTML = '<p role="alert">Could not load the portal. Check that the server is running, then reload this page.</p>';
      throw err;
    }
  }
}
window.addEventListener("hashchange", () => { route(); main.focus(); });
loadWorkspace().catch(() => {});
