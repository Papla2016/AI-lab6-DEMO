"use strict";

const glyphs = {
  inquiries: 'M3 4h18v13H9l-5 4v-4H3z M7 9h10M7 13h6',
  dashboard: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  registry: 'M2 7V5a2 2 0 0 1 2-2h6l3 3h7a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2z M2 10h20',
  tasks: 'M9 5H5v16h14V5h-4 M9 3h6v4H9z M8.5 14l2.5 2.5 5-6',
  approvals: 'M12 2l9 4v6q0 6-9 10-9-4-9-10V6z M8.5 11.5l2.5 2.5 5-5',
  documents: 'M5 3h9l5 5v13H5z M14 3v6h5 M9 13h6 M9 17h4',
  payments: 'M3 5h18v14H3z M3 10h18 M7 15h4',
  portfolio: 'M3 3v18h18 M8 16v-4 M13 16V5 M18 16V8',
  case: 'M3 5h18v14H3z M7 9h3v3H7z M7 15h10 M14 9h3',
  admin: 'M8 3a4 4 0 1 0 0 8 4 4 0 0 0 0-8 M2 21v-2a6 6 0 0 1 12 0v2 M16 9h6 M19 6v6',
  refresh: 'M20 6v5h-5 M4 18v-5h5 M20 11a8 8 0 0 0-14-5 M4 13a8 8 0 0 0 14 5',
  logout: 'M11 3H4v18h7 M10 12h12 M17 7l5 5-5 5',
  arrow: 'M5 12h14 M13 6l6 6-6 6',
  add: 'M12 4v16 M4 12h16',
  done: 'M21 12a9 9 0 1 1-9-9 M9 11l4 4 8-10',
};
function icon(key) {
  return '<svg class="glyph" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="' + glyphs[key] + '"/></svg>';
}
const workspaceLabels = {
  inquiries: "Справочная очередь", dashboard: "Рабочий стол", registry: "Реестр дел", tasks: "Мои задачи",
  approvals: "Согласования", documents: "Документы", payments: "Платежи",
  portfolio: "Отчётность", admin: "Пользователи", case: "Карточка дела",
};
const workHints = {
  tasks: "Поручения и следующие действия по доступным делам",
  approvals: "Актуальные версии расчётов, ожидающие решения",
  documents: "Материалы дел с доступом на момент выдачи",
  payments: "Распоряжения по возмещению и расходам · RUB",
  portfolio: "Финансовый срез по дате регистрации дел · RUB",
};
let workFilters = {};
const viewTitle = k => k === "tasks" && is("manager") ? "Задачи отдела" : workspaceLabels[k];

function shell() {
  const links = is("admin") ? ["admin"] : [
    "dashboard", "registry", "tasks", ...(is("intake","manager") ? ["inquiries"] : []),
    ...(is("adjuster", "manager", "control") ? ["approvals"] : []),
    "documents", ...(is("finance", "control", "manager") ? ["payments", "portfolio"] : [])
  ];
  const headAction = (key, title) =>
    '<button type="button" class="icon-action" data-action="' + key + '" title="' + title +
    '" aria-label="' + title + '">' + icon(key) + '</button>';
  root.innerHTML = '<div class="product-shell"><nav class="workspace-nav" aria-label="Рабочее пространство">' +
    brand + '<div class="nav-caption">Урегулирование</div>' +
    links.map(key => '<button type="button" class="workspace-link ' +
      (screen === key || (screen === "case" && key === "registry") || key === "admin" ? "current" : "") +
      '" data-action="workspace" data-key="' + key + '">' + icon(key) + viewTitle(key) + '</button>').join("") +
    '<div class="nav-foot"><span class="connection-dot"></span> Синтетические данные</div></nav>' +
    '<div class="body-pane"><header class="bar"><div class="top">' +
    '<div class="row"><span class="top-context">Урегулирование <span> / </span> <b>' +
    (is("admin") ? "Доступ" : viewTitle(screen)) + '</b></span><span class="tag">Тестовый контур · MOCK</span></div>' +
    '<div class="row">' + headAction("refresh", "Обновить") +
    '<div class="avatar">' + esc(me.login.charAt(0).toUpperCase()) + '</div>' +
    '<div class="user-identity"><b>' + esc(roles[me.login]) +
    '</b><small>' + esc(me.login) + ' · ' + esc(me.dept) + '</small></div>' +
    headAction("logout", "Выйти") + '</div></div></header><main class="page"></main></div></div>';
}

function workTable(view, entries) {
  const headers = {
    tasks: ["Задача", "Исполнитель", "Срок", "Состояние"],
    approvals: ["Расчёт", "Автор", "Ущерб", "Франшиза", "К утверждению"],
    documents: ["Материал", "Формат", "Автор", "Этап", "Добавлен · UTC"],
    payments: ["Распоряжение", "Получатель", "Компонент", "Сумма", "Состояние"],
    portfolio: ["Дата приёма", "Резерв", "В распоряжениях¹", "Оплачено", "Возвраты", "Поступило"],
  };
  if (!entries.length) return '<div class="empty"><h3>Записей нет</h3><p>Проверьте фильтры и область доступа.</p></div>';
  return '<div class="scroll"><table class="register-table"><thead><tr>' +
    ["Номер дела", ...headers[view]].map(x => '<th>' + x + '</th>').join("") +
    '</tr></thead><tbody>' + entries.map(x => {
      const tab = x.tab || {approvals:"Расчёт",documents:"Материалы",payments:"Финансы",portfolio:"Срезы"}[view];
      let fields;
      switch(view) {
        case "tasks": fields = [esc(x.title), esc(x.assignee), esc(x.due), badge(x.state)]; break;
        case "approvals": fields = ["№" + x.nr, esc(x.author), rub(x.gross), rub(x.fee), rub(x.total)]; break;
        case "documents": fields = ['<a href="/api/files/' + x.nr + '">' + esc(x.name) + '</a>', esc(x.state), esc(x.actor), x.stage, date(x.at)]; break;
        case "payments": fields = ["№" + x.nr + " · v" + x.version, esc(x.recipient), esc(x.component), rub(x.amount), badge(x.state)]; break;
        case "portfolio": fields = [esc(x.at), rub(x.reserve), rub(x.pending ?? 0), rub(x.paid ?? 0), rub(x.returned ?? 0), rub(x.receipts ?? 0)]; break;
      }
      return '<tr><td><button class="case-link" data-action="pick" data-key="' + esc(x.cid) +
        '" data-tab="' + esc(tab) + '">' + esc(x.cid) + '</button></td>' +
        fields.map(value => '<td>' + value + '</td>').join("") + '</tr>';
    }).join("") + '</tbody></table></div>';
}

async function renderWorkList(view) {
  const page = $(".page");
  page.innerHTML = '<div class="section-head"><div><h1>' + viewTitle(view) +
    '</h1><p>' + workHints[view] + '</p></div></div><div class="work-results" aria-live="polite"></div>';
  const content = page.querySelector(".work-results");
  const filters = workFilters[view] ||= {page:1};
  content.innerHTML = '<p class="loading">Загрузка…</p>';
  try {
    const data = await api("/work/" + view + "?" + new URLSearchParams(filters));
    if (!content.isConnected || screen !== view) return;
    const pages = Math.max(1, Math.ceil(data.total/data.size));
    const totals = data.totals;
    let summary = "";
    if (view === "portfolio") {
      summary = '<div class="stats">' + [
        ["Резерв · известный", totals.reserve], ["В распоряжениях¹", totals.pending],
        ["Оплачено", totals.paid], ["Поступило", totals.receipts],
      ].map(([label, amount]) => '<div class="metric"><small>' + label + '</small><b>' +
        rub(amount) + '</b></div>').join("") + '</div><p>Возвраты банка: ' + rub(totals.returned) + ' · Без оценки резерва: ' +
        totals.unestimated + '. ¹ В проверке, готовы и отправлены. Общий счёт в ожидании показан у основного дела, оплата — по распределению.</p>';
    }
    const options = [["", "Все состояния"], ...data.states.map(x => [x.state, x.state + " · " + x.count])];
    if (filters.state && !data.states.some(x => x.state === filters.state)) options.push([filters.state, filters.state + " · 0"]);
    content.innerHTML = '<section class="box registry-box"><form class="filterbar" id="work-filter">' +
      input("q", "Поиск", filters.q || "", "search", false) +
      (view === "portfolio" ? input("start", "Принято с", filters.start || "", "date", false) +
        input("end", "Принято по", filters.end || "", "date", false) : select("state", "Состояние", options)) +
      '<button>Найти</button></form>' + summary + '<div class="register-summary">Найдено записей: <strong>' +
      data.total + '</strong></div>' + workTable(view, data.items) + '<div class="pagination">Страница ' +
      data.page + ' из ' + pages + '<div class="row">' +
      (data.page > 1 ? btn("work-page", "Назад", data.page - 1) : "") +
      (data.page < pages ? btn("work-page", "Далее", data.page + 1) : "") + '</div></div></section>';
    const f = $("#work-filter");
    if (f.elements.state) f.elements.state.value = filters.state || "";
    f.onsubmit = e => {
      e.preventDefault();
      e.stopPropagation();
      workFilters[view] = Object.fromEntries([...new FormData(f)].filter(([,v])=>v));
      renderWorkList(view);
    };
  } catch (e) {
    if (content.isConnected) content.innerHTML = '<p class="note">' + esc(e.message) + '</p>' + btn("workspace", "Повторить", view);
  }
}

function assignments() {
  let html = "";
  const people = c.staff?.map(x => [x.login, roles[x.login] + " · " + x.login]);
  if (people && c.status !== "Закрыто") html += box("Новое поручение", form("task",
    grid(input("title", "Задача") + select("assignee", "Исполнитель", people) + input("due", "Срок", "", "date")),
    "Назначить задачу"));
  if (is("manager") && c.status !== "Закрыто") {
    const next = c.staff.filter(x=>x.role === "adjuster" && x.login !== c.owner);
    html += box("Ответственный · " + c.owner, next.length ?
      form("handover",grid(select("assignee","Новый урегулировщик",next.map(x => x.login)) + reason()) +
      "<p>Незавершённые поручения прежнего ответственного перейдут вместе с делом. Сроки сохранятся.</p>",
        "Передать дело") : "<p>Нет доступной замены в подразделении.</p>");
  }
  if (c.handover.length) {
    const latest = c.handover.at(-1);
    html += box("Передачи дела",table(["Дата","От кого","Кому","Передал","Основание","Подтверждение"],
      c.handover.map(x=>[date(x.at),x.previous,x.assignee,x.actor,x.reason,x.accepted ?
        date(x.accepted)+" · "+x.confirmation : "—"])) +
      (mine() && c.status !== "Закрыто" && latest.stage === c.stage && latest.assignee === me.login && !latest.accepted ?
        form("accept_work", grid(input("reason","Проверка сроков")), "Подтвердить приём") : ""));
  }
  for (const t of c.work) {
    html += box(t.title, info({"Исполнитель":t.assignee, "Срок":t.due, "Поставил":t.creator,
      "Состояние":t.completed ? "Выполнено" : "Назначено", "Результат":t.resolution}) +
      (!t.completed && me.login === t.assignee ? form("complete", hidden("id",t.id) +
        grid(input("reason","Результат работы")), "Завершить задачу") : "") +
      (!t.completed && is("manager") ? form("delegate", hidden("id",t.id) +
        grid(select("assignee","Новый исполнитель",people.filter(x => x[0] !== t.assignee)) + reason()),"Передать") : ""));
  }
  return html || "<p>Нет доступных поручений.</p>";
}

function distribution(data) {
  let offset = 0;
  const colors = ["#0b827b", "#597ce1", "#f0aa46", "#8669ca", "#47a8c0", "#41617c", "#8ac2a0", "#c77d98", "#858795"];
  const ring = data.statuses.map((x, i) => {
    const pct = x.count * 100 / data.scope_total;
    const segment = '<circle cx="64" cy="64" r="52" pathLength="100" stroke="' +
      colors[i % colors.length] + '" stroke-dasharray="' + Math.max(0,pct - (data.statuses.length > 1 ? .35 : 0)) +
      ' 100" stroke-dashoffset="' + -offset + '" />';
    offset += pct;
    return segment;
  }).join("");
  return '<section class="box distribution"><h2>Статусы дел</h2>' +
    '<div class="ring"><svg viewBox="0 0 128 128" fill="none" stroke-width="14" aria-hidden="true">' +
    '<circle cx="64" cy="64" r="52" stroke="#edf1f6"/>' + ring + '</svg><div><b>' +
    data.scope_total + '</b><small>Всего дел</small></div></div>' +
    data.statuses.map((x, i) => '<button class="status-row" data-action="status-filter" data-key="' +
      esc(x.status) + '"><span><svg width="9" height="9"><circle r="4" cx="4.5" cy="4.5" fill="' +
      colors[i % colors.length] + '"/></svg>' + esc(x.status) + '</span><strong>' + x.count +
      '</strong></button>').join("") + '<p class="scope-note">В пределах роли и подразделения</p></section>';
}

async function renderInquiries() {
  const page = $(".page");
  const filters = workFilters.inquiries ||= {q:"",page:1};
  const query = new URLSearchParams(filters);
  try {
    const data = await api("/inquiries?" + query);
    if (!page.isConnected || screen !== "inquiries" || query.toString() !== new URLSearchParams(workFilters.inquiries).toString()) return;
    const pages = Math.ceil(data.total/10);
    page.innerHTML = '<div class="section-head"><div><h1>Справочная очередь</h1>' +
      '<p>Обращения вне имущественного страхования. Дело и резерв не создаются.</p></div></div>' +
      (is("intake") ? box("Новое обращение", form("inquiry", grid(input("text","Исходный текст") +
        input("external","Ключ сообщения",crypto.randomUUID?.() || String(Date.now()))), "Принять обращение")) : "") +
      box("Поиск по обращениям",form("find_inquiry", input("q","Номер, ключ или текст",filters.q,"search",false),"Найти") +
        '<p>Найдено записей · ' + data.total + '</p>') +
      data.items.map(x=>box(x.id + " · " + (x.resolved ? "Завершено" : "На рассмотрении"),
        info({"Текст":x.text,"Принято":date(x.registered),"Оператор":x.actor,"Ключ":x.external,"Решение":x.resolution,
              "Руководитель":x.resolver,"Завершено":date(x.resolved)}) +
        (!x.resolved && is("manager") ? form("answer_inquiry",hidden("ref",x.id)+reason(),"Завершить обращение") : ""))).join("") +
      (filters.page > 1 ? btn("inquiry-page","Назад",filters.page-1) : "") +
      (filters.page < pages ? btn("inquiry-page","Далее",filters.page+1) : "");
  } catch(e) {
    if (page.isConnected) toast(e.message,true);
  }
}
