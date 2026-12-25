"use strict";
const $ = (s) => document.querySelector(s),
  root = $("#root");
const esc = (x) =>
  String(x ?? "—").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const rub = (x) =>
  x == null
    ? "—"
    : (x / 100).toLocaleString("ru-RU", { minimumFractionDigits: 2 }) + " ₽";
const date = (x) =>
  String(x || "")
    .slice(0, 19)
    .replace("T", " ");
const today = () => new Date().toISOString().slice(0, 10);
let me,
  c,
  cid,
  tab = "Обзор",
  cases = [],
  timer;
let screen = "dashboard";
let registryState = { q: "", status: "", sort: "newest", page: 1 };
const roles = {
  intake: "Приём",
  adjuster: "Урегулирование",
  expert: "Эксперт",
  manager: "Руководитель",
  finance: "Финансы",
  checker: "Финансы · проверка",
  reviewer: "Пересмотр",
  control: "Контроль",
  lawyer: "Юрист",
  admin: "Администратор",
  guest: "Второй эксперт",
  north: "Руководитель · Север",
};
const brand =
  '<div class="brand"><svg viewBox="0 0 40 40"><path fill="#8fe0bc" d="M20 1 38 14v14L20 39 2 28V14z"/><path fill="#134d50" d="M9 17 20 9l11 8v9l-8 5V20h-6v11l-8-5z"/></svg>Опора дома</div>';
function toast(text, err = false) {
  clearTimeout(timer);
  const t = $("#toast");
  t.hidden = false;
  t.className = err ? "err" : "";
  t.textContent = text;
  timer = setTimeout(() => (t.hidden = true), 5500);
}
async function api(url, data) {
  const opt = { headers: { "X-CSRF": me?.csrf || "" } };
  if (data) {
    opt.method = "POST";
    if (data instanceof FormData) opt.body = data;
    else {
      opt.headers["Content-Type"] = "application/json";
      opt.body = JSON.stringify(data);
    }
  }
  const res = await fetch("/api" + url, opt);
  if (res.status === 401 && url != "/login") {
    signIn();
    throw Error("Войдите в систему");
  }
  const value = await res.json().catch(() => null);
  if (!res.ok)
    throw Error(
      typeof value?.detail === "string"
        ? value.detail
        : "Ошибка запроса · " + res.status,
    );
  return value;
}
const box = (title, body) =>
  '<section class="box"><h2>' + esc(title) + "</h2>" + body + "</section>";
const grid = (x) => '<div class="grid">' + x + "</div>";
const info = (data) =>
  '<div class="fields">' +
  Object.entries(data)
    .map(([k, v]) => "<div><small>" + esc(k) + "</small><span>" + esc(v) + "</span></div>")
    .join("") +
  "</div>";
const table = (heads, rows) =>
  rows.length
    ? '<div class="scroll"><table><thead><tr>' +
      heads.map((h) => "<th>" + esc(h) + "</th>").join("") +
      "</tr></thead><tbody>" +
      rows
        .map(
          (r) =>
            "<tr>" + r.map((v) => "<td>" + esc(v) + "</td>").join("") + "</tr>",
        )
        .join("") +
      "</tbody></table></div>"
    : "<p>Записей пока нет</p>";
function input(k, label, v = "", type = "text", required = true) {
  return (
    "<label>" +
    esc(label) +
    '<input name="' +
    k +
    '" type="' +
    type +
    '" value="' +
    esc(v) +
    '" ' +
    (required ? "required" : "") +
    (type == "number" ? ' step="any" min="0"' : "") +
    "></label>"
  );
}
const money = (k, l, v) => input(k, l, v, "number");
const select = (k, l, opts) =>
  "<label>" +
  esc(l) +
  '<select name="' +
  k +
  '">' +
  opts
    .map(
      (o) =>
        '<option value="' +
        esc(Array.isArray(o) ? o[0] : o) +
        '">' +
        esc(Array.isArray(o) ? o[1] : o) +
        "</option>",
    )
    .join("") +
  "</select></label>";
const tick = (k, l, on = false) =>
  '<label class="check"><input type="checkbox" name="' +
  k +
  '" ' +
  (on ? "checked" : "") +
  "> " +
  esc(l) +
  "</label>";
const hidden = (k, v) =>
  '<input type="hidden" name="' + k + '" value="' + esc(v) + '">';
const form = (op, html, label) =>
  '<form data-op="' +
  op +
  '" data-case="' +
  esc(c?.id) +
  '" data-rev="' +
  esc(c?.rev) +
  '">' +
  html +
  "<button>" +
  esc(label) +
  "</button></form>";
const reason = (v = "") => input("reason", "Основание", v);
const btn = (action, text, key = "", cls = "light") =>
  '<button type="button" class="' +
  cls +
  '" data-action="' +
  action +
  '" data-key="' +
  esc(key) +
  '">' +
  esc(text) +
  "</button>";
const is = (...a) => a.includes(me.role);
const mine = () => is("adjuster") && me.login === c.owner;
function signIn() {
  requestId++;
  me = c = cid = null;
  cases = [];
  root.innerHTML =
    '<div class="welcome"><div class="entry"><div class="intro">' +
    brand +
    '<h1>Урегулирование<br>убытков</h1><p>Дела, осмотры и выплаты по имущественному страхованию</p><svg class="art" viewBox="0 0 500 215" fill="none" stroke="#92d7b6" stroke-width="1.5"><path d="M-20 210 172 95 352 199M29 225l144-84 128 74M172 95v46M333 186V84l105-62 85 48M438 22v135l-101 59M267 150V70L375 6l63 16M267 70l66 14M350 184v-69l64-38v69zM227 126V42L152 0 77 44v109M152 0v106M77 44l75 45 75-47M104 137V88l25 15v20M438 157l84 45"/><path fill="#a0e3c3" d="M374 137v-22l16-10v22z"/></svg></div><div class="sign"><p>Учебная среда · А.17</p><h1>Вход в систему</h1>' +
    form(
      "login",
      select(
        "login",
        "Учётная запись",
        Object.entries(roles).map(([k, v]) => [k, v + " · " + k]),
      ) + input("password", "Пароль", "", "password"),
      "Войти",
    ) +
    "<small>Только синтетические данные. Договоры и банк работают в режиме MOCK.</small></div></div></div>";
}
async function start() {
  me = await api("/me");
  cid = null;
  c = null;
  screen = "dashboard";
  workFilters = {};
  registryState = { q: "", status: "", sort: "newest", page: 1 };
  tab = "Обзор";
  await refresh();
}
let requestId = 0;
async function refresh() {
  const request = ++requestId;
  if (screen !== "case") {
    render();
    return;
  }
  const items = await api("/cases");
  if (cid && items.length === 100 && !items.some((x) => x.id === cid)) {
    try {
      items.unshift(await api("/lookup/" + encodeURIComponent(cid)));
    } catch (e) {
      if (!me) return;
    }
  }
  if (request !== requestId) return;
  const target = items.some((x) => x.id === cid) ? cid : null;
  const record = target ? await api("/cases/" + target) : null;
  if (request !== requestId || !me) return;
  cases = items;
  cid = target;
  c = record;

  render();
}
function render() {
  const nav = is("intake")
    ? ["Обзор", "Материалы", "Обращения"]
    : is("expert")
      ? ["Обзор", "Осмотр", "Материалы"]
      : [
          "Обзор",
          "Материалы",
          "Осмотр",
          "Расчёт",
          "Финансы",
          "Обращения",
          "Срезы",
          "История",
        ];
  if (c?.work) nav.push("Задачи");
  shell();
  if (is("admin")) {
    $(".page").innerHTML = box(
      "Доступ сотрудников",
      me.users
        .filter((x) => x.login != "admin")
        .map(
          (x) =>
            '<div class="toolbar line">' +
            esc(x.login + " · " + roles[x.login]) +
            btn(
              "toggle",
              x.active ? "Заблокировать" : "Восстановить",
              x.login,
            ) +
            "</div>",
        )
        .join(""),
    );
    return;
  }
  if (screen !== "case") {
    if (screen === "inquiries") renderInquiries();
    else if (workHints[screen]) renderWorkList(screen);
    else renderWorkspace();
    return;
  }
  let body = "<p>Нет назначенных дел. Обновите список после назначения.</p>";
  if (tab === "new")
    body = box(
      "Регистрация обращения",
      form(
        "register",
        grid(
          select("source", "Канал", ["Оператор","Реестр"]) +
            input("contact", "Контакт", "new@example.invalid") +
            input("amount", "Заявленный ущерб, ₽", "", "number", false) +
            input("description", "Описание повреждения") +
            input("received", "Поступило", today(), "date") +
            input("start", "Начало события", "", "date", false) +
            input("end", "Конец интервала", "", "date", false) +
            input(
              "external",
              "Ключ сообщения",
              crypto.randomUUID?.() || String(Date.now()),
            ),
        ),
        "Зарегистрировать",
      ),
    );
  else if (c) {
    const calc = c.calcs?.filter((x) => x.stage === c.stage).at(-1);
    const paid = c.ledger
      ?.filter((x) => x.kind === "Оплата" && x.component === "Возмещение")
      .reduce((s, x) => s - x.amount, 0);
    const metrics = c.calcs
      ? '<div class="stats">' +
        [
          ["Признано · этап", calc?.gross],
          [
            "Согласовано · этап",
            calc?.decision?.verdict === "approved" ? calc.total : null,
          ],
          ["Выплачено за всё время", paid],
          [
            "Резерв возмещения",
            c.balances.find((x) => x.component === "Возмещение")?.value,
          ],
        ]
          .map(
            ([k, v]) =>
              '<div class="metric"><small>' +
              k +
              "</small><b>" +
              rub(v) +
              "</b></div>",
          )
          .join("") +
        "</div>"
      : "";
    body =
      '<div class="case-crumb">Реестр дел / Карточка</div><div class="toolbar"><h1>' +
      esc(c.id) +
      '</h1><div class="row"><small>Этап ' +
      c.stage +
      " · v" +
      c.rev +
      '</small><span class="badge">' +
      esc(c.status) +
      "</span></div></div>" +
      '<p class="case-subtitle">' + esc(c.description) + "</p>" +
      metrics +
      '<div class="tabs">' +
      nav.map((v) => btn("tab", v, v, v === tab ? "active" : "")).join("") +
      "</div>" +
      {
        Обзор: overview,
        Материалы: files,
        Осмотр: acts,
        Расчёт: calculate,
        Финансы: finance,
        История: historyView,
        Обращения: reviewPanel,
        Срезы: reports,
        Задачи: assignments,
      }[tab]();
  }
  $(".page").innerHTML =
    '<div class="layout">' +
    '<div class="work">' +
    body +
    "</div></div>";

}
const statusColor = (value) => ({
  Проведено: "done", Просрочено: "red", Выполнено: "done", Отказ: "red", Отправлено: "blue",
  Проверка: "amber", Назначено: "blue", Принято: "blue", Покрытие: "done",
  Закрыто: "done", Утверждено: "done", Оплата: "blue", Согласование: "amber",
  Отказано: "red", Доработка: "red", Уточнение: "amber", Осмотр: "blue", Пересмотр: "blue",
}[value] || "neutral");
const badge = (value) => '<span class="state ' + statusColor(value) + '">' + esc(value) + '</span>';

function workspaceTable(items) {
  if (!items.length) return '<div class="empty"><h3>Дела не найдены</h3><p>Попробуйте изменить параметры поиска.</p></div>';
  return '<div class="scroll"><table class="register-table"><thead><tr>' +
    ["Номер дела", "Объект / событие", "Статус", "Дата приёма", "Ответственный"].map(h => '<th>' + h + '</th>').join("") +
    '</tr></thead><tbody>' + items.map(x =>
      '<tr><td>' + btn("pick", x.id, x.id, "case-link") + '</td><td><strong>' +
      esc(x.description) + '</strong>' + (x.property ? '<small>' + esc(x.property) + '</small>' : '') + '</td><td>' +
      badge(x.status) + '</td><td class="nowrap">' + esc(x.received) + '</td><td>' +
      esc(x.owner) + '</td></tr>').join("") + '</tbody></table></div>';
}

async function renderWorkspace() {
  const page = $(".page");
  const mode = screen;
  const registry = mode === "registry";
  page.innerHTML = '<div class="section-head"><div><h1>' +
    (registry ? "Реестр страховых дел" : "Рабочий стол") +
    '</h1><p>' + (registry ? "Поиск и управление обращениями" : "Состояние доступных вам страховых дел") +
    '</p></div>' + (is("intake") ? btn("new", "+ Принять", "", "primary") : "") +
    '</div><div class="workspace-content" aria-live="polite"><div class="loading">Загрузка данных…</div></div>';
  const content = page.querySelector(".workspace-content");
  try {
    const params = new URLSearchParams(registry ? registryState : { size: 6 });
    const data = await api("/registry?" + params);
    if (!content.isConnected || screen !== mode) return;
    if (registry) {
      const pagination = Math.max(1, Math.ceil(data.total / data.size));
      const options = [["", "Все статусы"], ...data.statuses.map(x => [x.status, x.status])];
      if (registryState.status && !options.some(x => x[0] === registryState.status)) options.push([registryState.status, registryState.status]);
      const option = ([key, label], selected) => '<option value="' + esc(key) + '"' +
        (key === selected ? " selected" : "") + '>' + esc(label) + '</option>';
      content.innerHTML = '<section class="box registry-box"><div class="filterbar">' +
        '<label>Поиск<input id="registry-query" placeholder="Номер, объект, событие" value="' + esc(registryState.q) + '" maxlength="250"></label>' +
        '<label>Статус<select id="registry-status">' + options.map(x => option(x, registryState.status)).join("") + '</select></label>' +
        '<label>Сортировка<select id="registry-sort">' + [["newest","Сначала новые"],["oldest","Сначала старые"],["number","По номеру"],["status","По статусу"]].map(x => option(x, registryState.sort)).join("") +
        '</select></label>' + btn("registry-search", "Найти", "", "primary") +
        '</div><div class="register-summary">Найдено <strong>' + data.total +
        '</strong> из ' + data.scope_total + ' доступных дел</div>' +
        workspaceTable(data.items) + '<div class="pagination"><span>Страница ' + data.page + ' из ' +
        pagination + '</span><div class="row">' +
        (data.page > 1 ? btn("registry-page", "Назад", data.page - 1) : "") +
        (data.page < pagination ? btn("registry-page", "Далее", data.page + 1) : "") + '</div></div></section>';
      $("#registry-query").onkeydown = e => { if(e.key === "Enter") { e.preventDefault(); page.querySelector('[data-action="registry-search"]').click(); } };
      return;
    }
    const count = status => data.statuses.find(x => x.status === status)?.count || 0;
    const closed = count("Закрыто");
    const metrics = [
      ["Всего доступно", data.scope_total, ""],
      ["Новые обращения", count("Принято"), "Принято"],
      ["На согласовании", count("Согласование"), "Согласование"],
      ["Закрытые", closed, "Закрыто"],
    ];
    content.innerHTML = '<div class="dashboard-metrics">' +
      metrics.map(([label, value, key], index) => '<button class="dashboard-metric" data-action="status-filter" data-key="' +
        esc(key) + '"><span class="metric-icon">' + icon(["registry","documents","approvals","done"][index]) +
        '</span><span>' + esc(label) + '</span><strong>' + value + '</strong>' +
        icon("arrow") + '</button>').join("") +
      '</div><div class="dashboard-grid"><section class="box latest"><div class="toolbar"><h2>Последние обращения</h2>' +
      btn("workspace", "Все дела", "registry", "light") + '</div>' + workspaceTable(data.items) +
      '</section>' + distribution(data) + '</div>';
  } catch (err) {
    if (content.isConnected) content.innerHTML = '<div class="note">' + esc(err.message) + '</div>' + btn("workspace", "Повторить", mode);
  }
}

function overview() {
  let html = box(
    "Карточка обращения",
    info({
      Повреждение: c.description,
      Событие: c.event,
      "Дата события": c.event_from
        ? c.event_from + (c.event_to !== c.event_from ? " — " + c.event_to : "")
        : "Требует уточнения",
      "Дата приёма": c.received,
      Заявитель: c.contact,
      Урегулировщик: c.owner,
      Эксперт: c.expert,
      "Следующий шаг": {
        Принято: "Уточнить договор",
        Уточнение: "Повторить запрос",
        Покрытие: "Назначить осмотр",
        Осмотр: "Получить акт",
        "Акт получен": "Рассчитать ущерб",
        Согласование: "Решение руководителя",
        Доработка: "Новая версия расчёта",
        Утверждено: "Распределить сумму",
        Отказано: "Подготовить заключение",
        Оплата: "Проверить движения и закрытие",
        Закрыто: "Архив и пересмотр",
        Пересмотр: "Дополнительный осмотр",
      }[c.status],
    }),
  );
  if (c.matches?.length) html += box("Возможные совпадения", "<p>Сверьте контакт и обстоятельства. Дела не объединяются автоматически.</p>" +
    c.matches.map(m=>'<div class="line">' + btn("pick",m.id,m.id) + " · " + esc(m.received) + " · " +
      esc(m.description) + '</div>').join(""));
  if (c.deliveries?.length) {
    html += '<details class="box"' + (c.deliveries.some(d=>d.result==="Конфликт" && !d.reviewed) ? " open" : "") +
      '><summary>Входящие сообщения · ' + c.deliveries.length + '</summary>' +
      c.deliveries.slice().reverse().map(d=>'<div class="line"><b>' + esc(d.source + " · " + d.external + " · " + d.result) +
        '</b>' + info({"Дата":date(d.at),"Описание":d.body.description,"Контакт":d.body.contact,
           "Ущерб со слов заявителя":rub(d.body.amount),"Результат разбора":d.choice ?
           d.choice + " · " + d.reviewer + " · " + d.reason : null}) +
        '<small>SHA-256 · ' + esc(d.raw) + '<br>После нормализации · ' + esc(d.normalized) + '</small>' +
        (is("manager") && d.result==="Конфликт" && !d.reviewed ?
          form("review_delivery",hidden("id",d.id) + grid(select("choice","Действие",
           [["Сохранить","Оставить данные дела"],["Изменить","Применить контакт и описание до проверки договора"]]) + reason()),
           "Завершить проверку") : "") + '</div>').join("") + '</details>';
  }
  if (!c.calcs) return html;
  if (c.tasks.some((t) => !t.resolution))
    html +=
      '<div class="note">Требуется разбор. Откройте вкладку «Финансы».</div>';
  if (c.sample != null)
    html += box(
      "Контрольный набор А.17",
      info({
        "Ущерб по примеру": rub(c.sample),
        Франшиза: rub(c.deductible),
        Объект: c.property,
      }),
    );
  const p = c.policy;
  if (!p && is("manager"))
    html += box("Связать с событием", form("link_event", grid(
      input("source", "Номер связанного дела") + reason()), "Подтвердить связь"));
  if (!p && is("manager") && c.event_history.length && c.event_history[0].previous !== c.event)
    html += box("Отделить дело от события", form("unlink_event", grid(reason()), "Подтвердить отделение"));
  if (c.event_history.length)
    html += box("Связи событий", table(["Было", "Стало", "Дело", "Основание", "Автор"],
      c.event_history.map(h => [h.previous, h.current, h.source, h.reason, h.actor])));
  if (p)
    html += box(
      "Снимок договора · MOCK",
      info({
        Номер: p.number,
        Условия: p.version,
        Период: p.start + " — " + p.end,
        Риск: p.risk,
        Объекты: p.objects.join(", "),
        Лимит: rub(p.limit),
        "Уже признано по договору": rub(c.exposure.committed),
        "Свободный лимит": rub(c.exposure.ceiling - c.exposure.committed),
        "Остаток франшизы по событию": rub(c.exposure.remaining_fee),
        Франшиза: rub(p.deductible),
        Выгодоприобретатель: p.beneficiary,
        Основание: p.reason,
        Автор: p.author,
      }),
    );
  else if (mine())
    html += box(
      "Проверка покрытия · MOCK",
      "<p>Учебные условия действуют в 2027 году. Для проверки сбоев укажите OFFLINE, UNKNOWN или INCOMPLETE.</p>" +
        form(
          "policy",
          grid(
            input("number", "Договор", "P-" + cid) +
              tick("shared", "Договор связанного дела того же события") +
              (!c.event_from
                ? input("date", "Уточнённая дата", "", "date")
                : "") +
              reason(),
          ),
          "Подтвердить покрытие",
        ),
    );
  if (c.participants.length)
    html += box(
      "Участники",
      table(
        ["Участник", "Связь", "Основание", "С", "До"],
        c.participants.map((x) => [
          x.person,
          x.role,
          x.basis,
          x.since,
          x.until_date,
        ]),
      ),
    );
  if (mine() && c.status !== "Закрыто")
    html +=
      '<details class="box"><summary>Добавить участника</summary>' +
      form(
        "participant",
        grid(
          input("person", "Идентификатор") +
            select("role", "Роль", [
              "Страхователь",
              "Собственник",
              "Заявитель",
              "Выгодоприобретатель",
              "Получатель",
              "Представитель",
            ]) +
            input("basis", "Основание") +
            input("since", "С", today(), "date") +
            input("until", "До", "", "date", false),
        ),
        "Добавить",
      ) +
      "</details>";
  if (mine() && c.files.length && c.policy)
    html +=
      '<details class="box"><summary>Новое приложение к договору</summary>' +
      form(
        "amend",
        grid(
          select(
            "file",
            "Файл",
            c.files.map((f) => [f.id, f.name]),
          ) +
            input("object", "Объект") +
            input("impact", "Влияние на расчёт и резерв"),
        ),
        "Передать на проверку",
      ) +
      "</details>";
  for (const a of c.amendments)
    html += box(
      "Проверка условий",
      info({
        Файл: a.file,
        Объект: a.object,
        Влияние: a.impact,
        Решение: a.result,
      }) +
        (!a.result && is("manager")
          ? form(
              "amend_decision",
              hidden("id", a.id) + grid(reason()),
              "Завершить проверку",
            )
          : ""),
    );
  if (c.reviews.length)
    html += box(
      "Вопросы пересмотра",
      table(
        ["Этап", "Основание", "Проверяющий", "Файл"],
        c.reviews.map((x) => [x.stage, x.question, x.reviewer, x.file]),
      ),
    );
  if (
    c.status !== "Закрыто" &&
    mine() &&
    ["approved","declined"].includes(current()?.decision?.verdict)
  )
    html += box(
      "Закрытие дела",
      form(
        "close",
        grid(input("reason", "Заключение для заявителя")),
        "Проверить и закрыть",
      ),
    );
  if (c.closings.length)
    html += box(
      "Заключения",
      table(
        ["Этап", "Итог", "Проведено", "Автор"],
        c.closings.map((x) => [x.stage, x.conclusion, rub(x.paid), x.actor]),
      ),
    );
  if (c.status === "Закрыто") {
    if (mine() || is("manager"))
      html += box(
        "Итоговое уведомление",
        form(
          "letter",
          grid(
            input("address", "Адрес", c.contact) +
              tick("confirm", "Заключение и адресат проверены"),
          ),
          "Сохранить в журнале",
        ),
      );
    if (is("manager"))
      html += box(
        "Допуск пересмотра",
        "<p>Сначала оператор принимает новые материалы. Выберите проверенный файл.</p>" +
          form(
            "reopen",
            grid(
              select(
                "file",
                "Доказательство",
                c.files.map((f) => [f.id, f.name]),
              ) +
                reason() +
                select("reviewer", "Независимый проверяющий", [
                  "reviewer",
                  "adjuster",
                ]) +
                input("representative", "Адрес представителя") +
                input("expires", "Полномочия до", "", "date"),
            ),
            "Открыть новый этап",
          ),
      );
  }
  return html;
}
function files() {
  const versions = c.files.filter(f => !f.sealed && !f.successor && f.stage === c.stage);
  const canEdit = c.status !== "Закрыто" && (is("expert", "intake") || mine());
  return box(
    "Материалы",
    c.files
      .map(
        (f) =>
          '<div class="line"><a href="/api/files/' +
          f.id +
          '">' +
          esc(f.name) +
          "</a> · №" + f.id + " · версия " + f.version +
          (f.successor ? " · заменён №" + f.successor : f.sealed ? " · в решении" : " · актуальная") +
          (f.previous ? "<br>Вместо №" + f.previous + " · " + esc(f.reason) : "") + " · " +
          esc(f.actor) +
          " · " +
          date(f.at) +
          "<br><small>" +
          esc(f.sha) +
          "</small></div>",
      )
      .join("") +
      (is("intake") || ((is("expert") || mine()) && c.status !== "Закрыто")
        ? form(
            "upload",
            '<p>TXT, PDF, PNG · до 30 файлов, до 80 МБ каждый</p><input type="file" name="files" multiple required>',
            "Принять материалы",
          )
        : "") +
      (canEdit && versions.length ? "<details><summary>Добавить новую версию</summary>" +
        form("revision", grid(select("previous", "Заменяемый документ", versions.map(f =>
            [f.id, "№" + f.id + " · " + f.name + " · v" + f.version])) + reason()) +
            '<input type="file" name="files" required>', "Сохранить версию") + "</details>" : ""),
  );
}
function visitPanel() {
  const active = c.visits.find(x => !x.ended);
  const coordinator = (mine() || is("manager")) && c.expert;
  if (!coordinator && !c.visits.length) return "";
  let html = c.visits.length ? table(["Эксперт","Местное время начала","Окончание","Статус","Основание","Завершение"],
    c.visits.map(v=>[v.expert,v.start,v.end,v.state,v.reason,v.cancellation])) : "";
  if (active && is("expert") && !active.confirmed)
    html += form("confirm_visit",hidden("id",active.id),"Подтвердить интервал");
  if (active && (coordinator || is("expert")))
    html += "<details><summary>Отмена интервала</summary>" +
      form("cancel_visit",hidden("id",active.id)+grid(reason()),"Отменить интервал")+"</details>";
  if (coordinator) html += "<details><summary>" + (active ? "Перенести осмотр" : "Запланировать осмотр") +
    "</summary>" + form("schedule", grid(input("start","С","", "datetime-local") +
    input("end","До","","datetime-local") + input("offset","Смещение от UTC, ±ЧЧ:ММ","+03:00") + reason()),
    "Предложить интервал") + "</details>";
  return box("График осмотров",html);
}
function acts() {
  const calendar = visitPanel();
  if (is("expert"))
    return calendar + box(
      "Новый акт · этап " + c.stage,
      form(
        "act",
        grid(
          input("visit", "Посещение", today(), "date") +
            input("facts", "Наблюдения") +
            input("statement", "Со слов заявителя") +
            input("cause", "Вероятная причина"),
        ) +
          '<div id="items">' +
          actLine() +
          "</div>" +
          btn("add", "+ Позиция") +
          " ",
        "Передать акт",
      ),
    );
  let html = "";
  if (
    (mine() || is("manager")) &&
    c.policy &&
    c.status !== "Закрыто" &&
    !["approved","declined"].includes(current()?.decision?.verdict)
  )
    html += box(
      "Поручение эксперту",
      form(
        "assign",
        grid(select("expert", "Исполнитель", ["expert", "guest"]) + reason()),
        "Назначить осмотр",
      ),
    );
  return (
    calendar + html +
    c.acts
      .map((x) =>
        box(
          "Акт №" + x.id + " · " + x.expert,
          info({
            Посещение: x.body.visit,
            Факты: x.body.facts,
            "Со слов": x.body.statement,
            Причина: x.body.cause,
          }) +
            table(
              ["Позиция", "Объект", "Объём", "Цена"],
              x.body.lines.map((l) => [
                l.name,
                l.object,
                l.qty + " " + l.unit,
                rub(l.price),
              ]),
            ),
        ),
      )
      .join("")
  );
}
function actLine(n = "", q = 1, p = 0, f = false) {
  const opts = ["Помещение", "Имущество"];
  return (
    '<div class="line item">' +
    grid(
      input("name", "Позиция", n) +
        select("object", "Объект", f ? opts.reverse() : opts) +
        input("unit", "Единица", "шт") +
        money("qty", "Количество", q) +
        money("price", "Цена, ₽", p),
    ) +
    btn("remove", "Убрать") +
    "</div>"
  );
}
function current() {
  return c.calcs.filter((x) => x.stage === c.stage).at(-1);
}
function routeInfo(r) {
  if (!r) return "";
  return info({"Маршрут":r.version + " · учебный", "Предел на событие":rub(r.limit),
    "Учтено по событию":rub(r.previous), "С учётом расчёта":rub(r.previous+r.requested),
    "Принятые позиции":r.accepted.join(", ") || "—", "Исключённые позиции":r.excluded.join(", ") || "—"}) +
    (r.previous+r.requested > r.limit ? '<p class="note">Заявленная сумма выше полномочий. Требуется отдельное решение.</p>' : "");
}
function calculate() {
  let html =
    c.stage > 1
      ? '<div class="note">Дополнительный расчёт. Включайте только новый ущерб. Проверьте прежние акты во вкладке «Осмотр».</div>'
      : "";
  const a = c.acts.filter((x) => x.stage === c.stage).at(-1),
    v = current();
  if (v && !v.decision && is("manager") && c.status === "Согласование")
    html += box(
      "Решение руководителя",
      routeInfo(c.route_preview) + form("approve", grid(reason()), "Утвердить расчёт") +
        form(
          "return",
          grid(input("reason", "Замечание")),
          "Вернуть на доработку",
        ) + '<details><summary>Отказать по заявленному ущербу</summary>' +
        form("decline",grid(input("reason","Основание отказа")), "Оформить отказ") + '</details>',
    );
  if (
    mine() &&
    a &&
    !c.expert &&
    c.status !== "Закрыто" &&
    !["approved","declined"].includes(v?.decision?.verdict)
  )
    html += box(
      "Оценка по акту №" + a.id,
      form(
        "calculate",
        hidden("act", a.id) +
          a.body.lines
            .map(
              (l, index) =>
                '<div class="line item"><b>' +
                esc(l.name) +
                " · " +
                esc(l.qty) +
                " " +
                esc(l.unit) +
                "</b>" +
                (c.prior_sources?.[index]
                  ? '<p class="note">Ранее признано · акт/строка ' + esc(c.prior_sources[index]) + '</p>'
                  : "") +
                grid(
                  tick("included", "Включить", !c.prior_sources?.[index]) +
                    money("price", "Цена, ₽", l.price / 100) +
                    money("wear", "Износ от 0 до 1", 0) +
                    reason(),
                ) +
                "</div>",
            )
            .join("") +
          (c.stage > 1 ? tick("compared", "Сверены прежние акты и доказательства. Включён только новый ущерб") : ""),
        "Сохранить и направить",
      ),
    );
  return (
    html +
      [...c.calcs]
        .reverse()
        .map((x) =>
          box(
            "Расчёт №" + x.id + " · этап " + x.stage,
            info({
              Автор: x.author,
              Ущерб: rub(x.gross),
              Франшиза: rub(x.fee),
              Итог: rub(x.total),
              Изменение: rub(x.delta),
              ...(x.exposure ? {"Лимит до расчёта": rub(x.exposure.ceiling - x.exposure.committed)} : {}),
              Решение: x.decision
                ? (x.decision.verdict === "approved"
                    ? (x.route?.partial ? "Частично утверждено" : "Утверждено")
                    : x.decision.verdict === "declined" ? "Отказано" : "Возврат") +
                  " · " +
                  x.decision.actor +
                  " · " +
                  x.decision.comment
                : "Без решения",
            }) +
              routeInfo(x.route) + table(
                ["Позиция", "Цена", "Износ", "Признано", "Основание"],
                x.body.map((l) => [
                  l.name,
                  rub(l.approved_price),
                  l.wear,
                  rub(l.amount),
                  l.reason,
                ]),
              ),
          ),
        )
        .join("") || "<p>Сначала получите акт осмотра</p>"
  );
}
function payees(fin) {
  const valid = c.rights.filter(r => r.valid);
  const candidates = c.participants.filter(p =>
    ["Получатель", "Выгодоприобретатель", "Представитель"].includes(p.role) &&
    !valid.some(r => r.person === p.person));
  let html = table(["Получатель", "Основание", "Доля", "Документ", "Проверка"],
    c.rights.map(r => [r.person, r.basis, r.share, "№" + r.file,
      r.valid ? r.actor + " · действует" : r.revocation || "Вне срока"]));
  if (is("manager") && c.status !== "Закрыто") {
    const docs = c.files.filter(f => current().documents.includes(f.id));
    if (candidates.length && !c.allocations.length) {
      html += form("grant_right", grid(
        select("participant", "Участник", candidates.map(p => [p.id, p.person + " · " + p.role])) +
        select("file", "Подтверждающий документ", docs.map(f => [f.id, f.name])) +
        money("share", "Подтверждённая доля от 0 до 1") +
        input("reason", "Основание проверки")), "Подтвердить право");
    }
    if (valid.length) html += '<details><summary>Отозвать право</summary>' +
      form("revoke_right", grid(select("id", "Право", valid.map(r => [r.id, r.person])) +
        reason()), "Отозвать право") + '</details>';
  }
  if (!valid.length)
    html += '<p class="note">Урегулировщик добавляет участника в обзоре. Руководитель подтверждает право по документу в разделе финансов.</p>';
  if (fin && valid.length && !c.allocations.length)
    html += form("allocate", valid.map(r => '<div class="item">' +
      hidden("right", r.id) + hidden("recipient", r.person) +
      hidden("share", r.share) + '</div>').join("") +
      grid(tick("confirm", "Подтверждаю остаток последней строке")), "Распределить");
  return box("Права и доли возмещения", html);
}
function finance() {
  const open = c.status !== "Закрыто",
    fin = is("finance") && open;
  let html = box(
    "Резервы",
    info(
      Object.fromEntries(
        ["Возмещение", "Эксперт", "Юрист"].map((k) => [
          k,
          rub(c.balances.find((x) => x.component === k)?.value),
        ]),
      ),
    ) +
      (fin || (mine() && open)
        ? "<details><summary>Пересмотреть оценку</summary>" +
          form(
            "reserve",
            grid(
              select("component", "Компонент", [
                "Возмещение",
                "Эксперт",
                "Юрист",
              ]) +
                money("amount", "Новый остаток, ₽") +
                reason(),
            ),
            "Сохранить оценку",
          ) +
          "</details>"
        : ""),
  );
  if (fin)
    html +=
      '<details class="box"><summary>Перевод между компонентами</summary>' +
      form(
        "transfer",
        grid(
          select("source", "Источник", ["Возмещение", "Эксперт", "Юрист"]) +
            select("target", "Назначение", ["Эксперт", "Юрист", "Возмещение"]) +
            money("amount", "Сумма, ₽") +
            reason(),
        ),
        "Перенести резерв",
      ) +
      "</details>";
  if (fin && c.transfers.some(t => t.reversible)) {
    html += '<details class="box"><summary>Отменить перенос</summary>' +
      form("reverse", grid(select("id", "Перенос", c.transfers.filter(t => t.reversible).map(t =>
        [t.id, "№" + t.id + " · " + t.source + " → " + t.target + " · " + rub(t.amount)])) +
        reason()), "Записать обратные движения") + "</details>";
  }
  if (open && is("manager","finance") || c.reconciliations.length) {
    html += box("Финансовая сверка", (open && is("finance","manager") ?
      form("reconcile", "", "Сверить обязательства и резервы") : "") +
      c.reconciliations.slice().reverse().map(r => '<details><summary>Сверка №' + r.id +
        ' · версия дела ' + r.rev + ' · ' + esc(r.actor) + ' · ' + date(r.at) + ' · замечаний ' +
        r.body.issues.length + '</summary>' + info({"К возмещению":rub(r.body.commitment),
          "Резерв возмещения":rub(r.body.reserve), "Оплачено":rub(r.body.paid),
          "В работе":rub(r.body.unpaid), "Счета к оплате":rub(r.body.bills)}) +
        r.body.issues.map(i => '<p class="note">' + esc(i) + '</p>').join("") + '</details>').join(""));
  }
  for (const m of c.deferred) {
    html += box("Подтверждена оплата №" + m.oid + " · ожидает учёта",
      '<p class="note">Восстановите резерв. Повторно передавать распоряжение в банк нельзя.</p>' +
      (fin ? form("post_confirmed", hidden("id",m.id) + grid(reason()), "Учесть подтверждение") : ""));
  }
  if (me.paused) html += '<p class="note">После восстановления отправка приостановлена до сверки.</p>';
  if (c.exchange.length) {
    html += box("Обмен с банком · MOCK", table(
      ["Документ", "Состояние", "Обращений", "Результатов", "Последняя проверка · UTC", "Ошибка"],
      c.exchange.map(x => ["№" + x.oid, x.state, x.attempts, x.processed, date(x.last_attempt), x.error])) +
      btn("refresh", "Обновить статус обмена"));
  }
  if (c.returns.length) html += box("Возвраты банка", table(["Документ", "Сумма", "Дата", "Подтверждение"],
      c.returns.map(x => ["№" + x.oid, rub(x.amount), x.effective, x.reference])));
  for (const task of c.tasks.filter((t) => !t.resolution))
    html += box(
      task.title,
      fin
        ? form(
            "resolve",
            hidden("id", task.id) + grid(reason()),
            "Завершить разбор",
          )
        : "Ожидает финансового специалиста",
    );
  const pending = c.orders.filter(
    (o) => !["Заменено", "Отказ", "Проведено"].includes(o.state),
  );
  html += box(
    "Распоряжения в работе",
    info({
      Количество: pending.length,
      "Возмещение, включая ожидающие проверки": rub(
        pending
          .filter((o) => o.component === "Возмещение")
          .reduce((s, o) => s + o.amount, 0),
      ),
    }),
  );
  if (current()?.decision?.verdict === "approved" && current().total) {
    html += payees(fin);
    for (const a of c.allocations) {
      const left =
        a.amount -
        c.orders
          .filter((o) => o.allocation === a.id && o.state !== "Заменено")
          .reduce((s, o) => s + o.amount, 0);
      html += box(
        a.recipient + " · " + rub(a.amount),
        info({ Доля: a.share, Основание: a.basis, Доступно: rub(left) }) +
          (fin && left > 0
            ? form(
                "order",
                hidden("allocation", a.id) +
                  grid(
                    money("amount", "К перечислению, ₽", left / 100) +
                      input("account", "Учебный счёт", "TEST-" + a.id),
                  ),
                sessionStorage.getItem("intent:" + me.login + ":" + cid + ":" + a.id)
                  ? "Повторить запрос с прежним ключом" : "Создать распоряжение",
              ) + (sessionStorage.getItem("intent:" + me.login + ":" + cid + ":" + a.id)
                ? btn("new-intent", "Сверено · начать другой транш", a.id) : "")
            : ""),
      );
    }
  }
  for (const o of [...c.orders].reverse()) {
    let controls = "";
    const key = hidden("id", o.id);
    if (fin && o.stage === c.stage) {
      if (o.state === "Проверка")
        controls +=
          o.creator === me.login
            ? "<p>Нужен другой финансовый специалист для проверки</p>"
            : form("verify", key, "Подтвердить реквизиты");
      if (!me.paused && !c.deferred.some(m => m.oid === o.id) && (o.state === "Готово" || (!me.bank_async && o.state === "Отправлено")))
        controls += form(
          "send",
          key + (me.bank_async ? grid(select("scenario", "Сценарий банка · MOCK", [
            ["paid", "Исполнение"], ["delayed", "Задержка · 30 с"],
            ["declined", "Отказ"], ["duplicate", "Повтор подтверждения"], ["returned", "Исполнение и возврат"]
          ])) : ""),
          o.sent
            ? "Повторить отправку с тем же ключом"
            : "Отправить в банк · MOCK",
        );
      if (["Отказ", "Проверка", "Готово"].includes(o.state))
        controls +=
          "<details><summary>Заменить реквизиты</summary>" +
          form(
            "replace",
            key + grid(input("account", "Новый счёт", "TEST-") + reason()),
            "Выпустить замену",
          ) +
          "</details>";
      if (!me.bank_async && ["Отправлено", "Проведено"].includes(o.state))
        controls +=
          "<details " +
          (o.paid ? "" : "open") +
          "><summary>Ответ банка · MOCK</summary>" +
          form(
            "bank",
            key +
              grid(
                input("reference", "ID подтверждения", "BANK-" + o.id) +
                  input("version", "Версия", o.version) +
                  money("amount", "Сумма, ₽", o.amount / 100) +
                  input("currency", "Валюта", "RUB") +
                  input(
                    "effective",
                    "Дата действия",
                    o.paid || today(),
                    "date",
                  ) +
                  select("result", "Результат", ["Проведено", "Отказ"]) +
                  input("reason", "Причина отказа", "Счёт закрыт"),
              ),
            "Принять результат",
          ) +
          "</details>";
    }
    html += box(
      "№" + o.id + " · " + o.state + " · " + rub(o.amount),
      info({
        Получатель: o.recipient,
        Назначение: o.component,
        Версия: o.version,
        Заменяет: o.previous,
        Автор: o.creator,
        Проверил: o.verifier,
        Основание: o.reason,
        ...(fin ? { Счёт: o.account } : {}),
      }) + controls,
    );
  }
  if (fin)
    html += box(
      "Общий счёт эксперта",
      form(
        "bill",
        grid(
          input("ref", "Номер счёта") +
            money("amount", "Сумма, ₽") +
            select(
              "other",
              "Второе дело",
              cases
                .filter((x) => x.id !== cid && x.status !== "Закрыто")
                .map((x) => x.id),
            ),
        ),
        "Принять счёт",
      ),
    );
  for (const b of c.bills)
    html += box(
      "Счёт " + b.ref + " · " + rub(b.amount),
      info({
        [b.cid]: rub(b.first),
        [b.other]: rub(b.first ? b.amount - b.first : null),
        Правило: b.rule,
        Состояние: b.state || "Не распределён",
      }) +
        (is("manager") && b.cid === cid && !b.oid
          ? form(
              "split_bill",
              hidden("id", b.id) +
                grid(
                  money("first", "На " + cid + ", ₽") +
                    input("rule", "Правило распределения"),
                ),
              "Утвердить и распределить",
            )
          : ""),
    );
  return (
    html +
    box(
      "Движения · RUB",
      table(
        ["Действие", "Компонент", "Изменение", "Остаток", "Основание", "Дата"],
        c.ledger.map((x) => [
          x.kind,
          x.component,
          rub(x.amount),
          rub(x.after),
          x.reason,
          x.effective,
        ]),
      ),
    )
  );
}
function historyView() {
  return (
    (is("control", "manager", "adjuster")
      ? '<p><a href="/api/archive/' + cid + '">Скачать архив с описью</a></p>'
      : "") +
    box(
      "Журнал уведомлений",
      table(
        ["Адрес", "Текст", "UTC"],
        c.letters.map((x) => [x.address, x.body, date(x.at)]),
      ),
    ) +
    box(
      "Сообщения банка · MOCK",
      table(
        ["ID", "Результат", "UTC"],
        c.messages.map((x) => [x.reference, x.result, date(x.at)]),
      ),
    ) +
    box(
      "История операций",
      table(
        ["UTC", "Автор", "Операция", "Итог", "Детали"],
        c.audit.map((x) => [date(x.at), x.actor, x.action, x.result, x.detail]),
      ),
    )
  );
}
root.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-action]");
  if (!b) return;
  const { action: a, key: k } = b.dataset;
  try {
    if (a === "pick") {
          screen = "case";
      cid = k;
      tab = b.dataset.tab || "Обзор";
      await refresh();
    }
    if (a === "tab" || a === "new") {
      screen = "case";
      tab = k || "new";
      render();
    }
    if (a === "workspace") {
      screen = k;
      if (k === "case") {
        tab = "Обзор";
        await refresh();
      } else render();
    }
    if (a === "status-filter") {
      registryState = { q: "", status: k, sort: "newest", page: 1 };
      screen = "registry";
      render();
    }
    if (a === "registry-search") {
      registryState = {
        q: $("#registry-query").value,
        status: $("#registry-status").value,
        sort: $("#registry-sort").value,
        page: 1,
      };
      renderWorkspace();
    }
    if (a === "inquiry-page") {
      workFilters.inquiries.page = Number(k);
      renderInquiries();
    }
    if (a === "work-page") {
      workFilters[screen].page = Number(k);
      renderWorkList(screen);
    }
    if (a === "registry-page") {
      registryState.page = Number(k);
      renderWorkspace();
    }
    if (a === "logout") {
      await api("/logout", {});
      signIn();
    }
    if (a === "refresh") await refresh();
    if (a === "toggle") {
      await api("/users/" + k, {});
      await start();
    }
    if (a === "new-intent" && confirm("Сверили ранее созданные распоряжения? Для отдельного транша будет использован новый ключ.")) {
      sessionStorage.removeItem("intent:" + me.login + ":" + cid + ":" + k);
      await refresh();
    }
    if (a === "remove") b.closest(".item").remove();
    if (a === "add") $("#items").insertAdjacentHTML("beforeend", actLine());

  } catch (err) {
    toast(err.message, true);
  }
});
root.addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.target,
    op = f.dataset.op,
    fd = new FormData(f),
    data = Object.fromEntries(fd);
  const button = f.querySelector("button:not([type=button])");
  if (button.disabled) return;
  button.disabled = true;
  const orderSlot = op === "order" ? "intent:" + me.login + ":" + f.dataset.case + ":" + data.allocation : null;
  try {
    if (op === "login") {
      await api("/login", data);
      await start();
      return;
    }
    if (op === "find_inquiry") {
      workFilters.inquiries = {q:data.q || "",page:1};
      await renderInquiries();
      return;
    }
    if (op === "inquiry" || op === "answer_inquiry") {
      const result = await api("/inquiries" + (data.ref ? "/" + encodeURIComponent(data.ref) : ""),data);
      toast("Справочная очередь · " + result.id);
      if (op === "inquiry") workFilters.inquiries={q:result.id,page:1};
      await renderInquiries();
      return;
    }
    if (op === "register") {
      screen = "case";
      cid = (await api("/cases", data)).id;
      tab = "Обзор";
    } else if (op === "upload" || op === "revision") {
      const out = await api("/upload/" + f.dataset.case, fd);
      toast(out.map((x) => x.name + " · " + x.result).join(", "), out.some(x => x.result !== "Принят"));
    } else {
      if (op === "schedule") {
        data.start += data.offset;
        data.end += data.offset;
        delete data.offset;
      }
      if (data.id) data.id = +data.id;
      if (data.act) data.act = +data.act;
      if (data.calc) {
        data.calc = +data.calc;
        data.position = +data.position;
      }
      if (data.confirm) data.confirm = true;
      if (data.shared) data.shared = true;
      if (data.compared) data.compared = true;
      if (["act", "calculate", "allocate"].includes(op)) {
        data[op === "allocate" ? "parts" : "lines"] = [
          ...f.querySelectorAll(".item"),
        ].map((line) =>
          Object.fromEntries(
            [...line.querySelectorAll("[name]")].map((x) => [
              x.name,
              x.type === "checkbox" ? x.checked : x.value,
            ]),
          ),
        );
      }
      if (orderSlot) {
        data.intent = sessionStorage.getItem(orderSlot) ||
          crypto.getRandomValues(new Uint32Array(4)).join("-");
        sessionStorage.setItem(orderSlot, data.intent);
      }
      const result = await api("/cases/" + f.dataset.case + "/" + op, {
        ...data,
        rev: Number(f.dataset.rev),
      });
      if (orderSlot) sessionStorage.removeItem(orderSlot);
      toast(result.note || "Сохранено", result.conflict);
    }
    await refresh();
  } catch (err) {
    toast(err.message, true);
  } finally {
    button.disabled = false;
  }
});
start().catch((e) => {
  if (me) toast(e.message, true);
});
function reviewPanel() {
  let html = "";
  if (is("intake") && c.targets.length)
    html += box(
      "Несогласие с решением",
      form(
        "dispute",
        grid(
          select(
            "calc",
            "Утверждённый расчёт",
            c.targets.map((x) => [x.id, "№" + x.id + " · этап " + x.stage]),
          ) +
            money("position", "№ позиции", 1) +
            input("question", "Предмет несогласия"),
        ),
        "Принять обращение",
      ),
    );
  if (!c.disputes) return html;
  for (const d of c.disputes) {
    let body = info({
      Расчёт: d.calc,
      Позиция: d.position,
      Вопрос: d.question,
      Вывод: d.finding,
      Проверяющий: d.reviewer,
      Файл: d.evidence,
      Итог: d.ruling,
      Ответ: d.response,
    });
    if (mine() && !d.finding)
      body += form(
        "finding",
        hidden("id", d.id) +
          grid(
            select(
              "file",
              "Доказательство",
              c.files.map((f) => [f.id, f.name]),
            ) + input("finding", "Независимый вывод"),
          ),
        "Передать вывод",
      );
    if (is("manager") && d.finding && !d.ruling)
      body += form(
        "rule",
        hidden("id", d.id) + grid(input("ruling", "Итог для заявителя")),
        "Утвердить вывод",
      );
    html += box("Обращение №" + d.id, body);
  }
  if (
    c.reviews.length &&
    is("manager") &&
    !c.revocations.some((x) => x.stage === c.stage)
  )
    html += box(
      "Полномочия представителя",
      form("revoke", grid(reason()), "Отозвать полномочия"),
    );
  if ((is("manager") || mine()) && c.disputes.some((x) => !x.response))
    html += box(
      "Ответ на обращения",
      form(
        "reply",
        grid(
          select("to", "Адресат", ["Заявитель", "Представитель"]) +
            reason() +
            tick("confirm", "Решения и получатель проверены"),
        ),
        "Направить в журнал",
      ),
    );
  return html || "<p>Нет обращений</p>";
}
function reports() {
  let html = "";
  if (is("lawyer"))
    html += box(
      "Новое взыскание",
      form(
        "recovery",
        grid(
          select(
            "id",
            "Оплата",
            c.orders
              .filter((x) => x.state === "Проведено")
              .map((x) => [x.id, "№" + x.id + " · " + rub(x.amount)]),
          ) +
            money("amount", "Сумма, ₽") +
            input("debtor", "Ответственное лицо") +
            input("basis", "Основание"),
        ),
        "Создать требование",
      ),
    );
  if (is("manager")) {
    const paid = c.orders.filter(o => o.allocation && o.state === "Проведено" &&
      !c.recoveries.some(r => r.payment === o.id) && !c.returns.some(r => r.oid === o.id));
    if (paid.length) html += '<details class="box"><summary>Требование возврата переплаты</summary>' +
      form("overpayment", grid(select("id", "Оплата", paid.map(o =>
        [o.id, "№" + o.id + " · " + o.recipient + " · " + rub(o.amount)])) +
        select("file", "Документ", c.files.filter(f => !f.successor).map(f => [f.id, f.name])) +
        money("amount", "Излишне выплачено, ₽") + reason()), "Зарегистрировать переплату") + "</details>";
  }
  html += box(
    "Взыскания",
    table(
      ["№", "Вид", "Должник", "Основание", "Требование", "Остаток"],
      c.recoveries.map((x) => [
        x.id, x.kind + " · платёж №" + x.payment + (x.file ? " · файл №" + x.file : ""),
        x.debtor,
        x.basis,
        rub(x.amount),
        rub(
          x.amount -
            c.receipts
              .filter((r) => r.recovery === x.id)
              .reduce((s, r) => s + r.amount, 0),
        ),
      ]),
    ),
  );
  if (is("finance"))
    html += box(
      "Поступление",
      form(
        "receipt",
        grid(
          input("ref", "Документ") +
            money("amount", "Сумма, ₽") +
            input("effective", "Дата действия", today(), "date"),
        ),
        "Принять поступление",
      ),
    );
  for (const x of c.receipts)
    html += box(
      x.ref + " · " + rub(x.amount),
      info({
        Действует: x.effective,
        Получено: date(x.registered),
        Требование: x.recovery,
      }) +
        (!x.recovery && is("finance")
          ? form(
              "apply_receipt",
              hidden("id", x.id) +
                grid(
                  select(
                    "recovery",
                    "Требование",
                    c.recoveries.map((r) => [
                      r.id,
                      "№" + r.id + " · " + r.debtor,
                    ]),
                  ),
                ),
              "Распределить поступление",
            )
          : ""),
    );
  if (is("finance", "manager", "control"))
    html += box(
      "Финансовый срез",
      form(
        "report",
        grid(
          input("cutoff", "На дату", today(), "date") +
            select("mode", "Режим", ["Известно тогда", "Пересчитано"]),
        ),
        "Сформировать отчёт",
      ),
    );
  for (const r of [...c.reports].reverse())
    html += box(
      "№" + r.id + " · " + r.mode + " · " + r.cutoff,
      "<p>" + esc(r.body.formula) + " · " +
        date(r.created) +
        " UTC · " +
        r.body.formula +
        " · v" +
        r.body.rev +
        "</p>" +
        info(
          Object.fromEntries(
            Object.entries(r.body.totals).map(([k, v]) => [k, rub(v)]),
          ),
        ) +
        table(
          ["Источник", "Действие", "Регистрация", "Сумма", "Документ"],
          r.body.details.map(([k, a, b, x, v]) => [k, a, b, rub(x), v]),
        ) +
        "<p>" +
        esc(r.body.late.join(" • ")) +
        "</p>",
    );
  return html;
}
