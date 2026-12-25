"""Run against an isolated, fresh OPORA_HOME only."""

import os

from playwright.sync_api import expect, sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
        args=["--no-sandbox"],
    )
    page = browser.new_page(viewport={"width": 1360, "height": 900})
    page.set_default_timeout(4000)
    page.on("pageerror", lambda e: print("JS", e))
    page.goto(os.getenv("OPORA_URL", "http://127.0.0.1:8017"))

    def button(text):
        page.get_by_role("button", name=text, exact=True).click()

    def login(name):
        if page.locator(".bar").count():
            button("Выйти")
        page.select_option("select[name=login]", name)
        page.fill("input[name=password]", os.getenv("OPORA_PASSWORD", "demo17"))
        button("Войти")
        page.wait_for_selector(".bar")
        if "cid" in globals():
            button("Реестр дел")
            button(cid)
            expect(page.get_by_role("heading", name=cid, exact=True)).to_be_visible()

    def send(op, index=0, status=200, **fields):
        form = page.locator(f'form[data-op="{op}"]').nth(index)
        for k, v in fields.items():
            f = form.locator(f"[name={k}]").first
            if f.evaluate("(el)=>el.tagName") == "SELECT":
                f.select_option(v)
            elif v is True:
                f.check()
            else:
                f.fill(str(v))
        previous = form.element_handle()
        with page.expect_response(lambda r: r.request.method == "POST") as event:
            form.locator("button:not([type=button])").click()
        res = event.value
        assert res.status == status, (op, res.text())
        if status == 200:
            page.wait_for_function("() => !document.querySelector('button:disabled')")
            page.wait_for_function("(form)=>!form.isConnected", arg=previous)
        print(op, res.status)
        return res.json()

    login("intake")
    expect(page.get_by_role("heading", name="Рабочий стол")).to_be_visible()
    expect(page.locator(".dashboard-metric")).to_have_count(4)
    button("Реестр дел")
    page.fill("#registry-query", "Квартира")
    button("Найти")
    expect(page.locator(".register-table tbody tr")).to_have_count(1)
    button("CL17001")
    expect(page.get_by_role("heading", name="CL17001", exact=True)).to_be_visible()
    button("Рабочий стол")
    expect(page.locator(".dashboard-metric")).to_have_count(4)
    button("+ Принять")
    cid = send("register", description="Залив квартиры", received="2027-03-15")["id"]
    login("adjuster")
    send("policy", date="2027-03-14", reason="Проверено")
    for person, basis in [("Собственник", "Право собственности"), ("Мастерская", "Договор")]:
        page.get_by_text("Добавить участника", exact=True).click()
        send("participant", person=person, role="Получатель", since="2027-01-01", basis=basis)
    button("Материалы")
    page.locator("[name=files]").set_input_files(
        {"name": "rights.txt", "mimeType": "text/plain", "buffer": b"rights"}
    )
    send("upload")
    button("Осмотр")
    send("assign", reason="Залив")
    page.get_by_text("Запланировать осмотр",exact=True).click()
    send("schedule",start="2027-03-16T08:30",end="2027-03-16T10:00",reason="Согласовано")
    login("expert")
    button("Осмотр")
    send("confirm_visit")
    expect(page.get_by_text("Подтверждён",exact=True)).to_be_visible()
    for _ in range(2):
        button("+ Позиция")
    for i, (name, price, obj) in enumerate([
        ("Потолок", 180000, "Помещение"),
        ("Встроенный шкаф", 80000, "Имущество"),
        ("Обогреватель", 12000, "Имущество"),
    ]):
        item = page.locator("#items .item").nth(i)
        item.locator("[name=name]").fill(name)
        item.locator("[name=object]").select_option(obj)
        item.locator("[name=price]").fill(str(price))
    send("act", visit="2027-03-16", facts="Вода", statement="Протечка", cause="Стояк")

    def calc(price):
        login("adjuster")
        button("Расчёт")
        page.locator("[name=included]").last.uncheck()
        for i, v in enumerate(["Покрыто", "По приложению", "Исключено"]):
            page.locator(".item input[name=reason]").nth(i).fill(v)
        return send("calculate", price=price)

    assert calc(170000)["total"] == 23500000
    login("manager")
    button("Расчёт")
    send("return", reason="Проверить цену")
    assert calc(180000)["total"] == 24500000
    login("manager")
    button("Расчёт")
    send("approve", reason="Подтверждаю")

    def fin(login_name="finance"):
        login(login_name)
        button("Финансы")

    button("Финансы")
    for basis in ["Собственник", "Договор"]:
        send("grant_right", share="0.5", reason=basis)
    fin()
    send("allocate")
    send("order")
    send("order")
    fin("checker")
    send("verify")
    send("verify")
    fin()
    send("send")
    send("send", index=1)
    send("bank", index=1, effective="2027-03-20")
    send("bank", effective="2027-03-20", result="Отказ")
    page.get_by_text("Заменить реквизиты").click()
    send("replace", account="TEST-3", reason="Смена")
    fin("checker")
    send("verify")
    fin()
    send("send")
    send("bank", effective="2027-03-20")
    page.locator("summary").filter(has_text="Ответ банка").last.click()
    assert send("bank", index=1, effective="2027-03-20")["duplicate"]
    send("bill", ref="INV-A", amount="12000", other="CL17002")
    login("adjuster")
    send("close", status=422, reason="Рано")
    login("manager")
    button("Финансы")
    send("split_bill", first="7000", rule="Часы")
    fin()
    send("verify")
    send("send")
    send("bank", effective="2027-03-20")
    login("adjuster")
    send("close", reason="Итог по акту")
    send("letter", confirm=True)
    button("История")
    expect(
        page.get_by_text("Итог по акту · Выплачено всего 245000.00 ₽")
    ).to_be_visible()
    for role in ["manager", "control"]:
        login(role)

        def get(url):
            return page.request.get(os.environ["OPORA_URL"] + "/api/" + url).json()

        d = get("cases/" + cid)
        assert len(get("cases")) == 5
        assert len(d["calcs"]) == 2
        assert sum(o["state"] == "Проведено" for o in d["orders"]) == 3
        assert sum(o["state"] == "Заменено" for o in d["orders"]) == 1
        assert (
            sum(o["state"] not in ["Проведено", "Заменено"] for o in d["orders"]) == 0
        )
        assert (
            sum(
                r["amount"]
                for r in d["ledger"]
                if r["kind"] == "Оплата" and r["component"] == "Возмещение"
            )
            == -24500000
        )
        assert all(r["value"] == 0 for r in d["balances"])
        assert (
            d["calcs"][1]["total"]
            == sum(i["amount"] for i in d["calcs"][1]["body"]) - d["calcs"][1]["fee"]
        )
    print("КЛ37 OK")
    login("intake")
    button("Материалы")
    page.locator("[name=files]").set_input_files(
        {"name": "evidence.txt", "mimeType": "text/plain", "buffer": b"evidence"}
    )
    send("upload")
    evidence_id = page.get_by_role("link", name="evidence.txt", exact=True).get_attribute("href").split("/")[-1]
    button("Обращения")
    send("dispute", question="Цена отделки")
    login("manager")
    send(
        "reopen",
        file=evidence_id,
        reason="Новая позиция",
        representative="rep@example.invalid",
        expires="2037-01-01",
    )
    login("reviewer")
    button("Обращения")
    send("finding", finding="Обосновано")
    button("Осмотр")
    send("assign", reason="Повторный осмотр")
    login("expert")
    button("Осмотр")
    for _ in range(2):
        button("+ Позиция")
    for _ in range(2):
        page.get_by_text("Убрать").last.click()
    send(
        "act",
        visit="2027-03-22",
        name="Перекрытие",
        price="9000",
        facts="Вода",
        statement="Залив",
        cause="Стояк",
    )
    login("reviewer")
    button("Расчёт")
    assert send("calculate", reason="Подтверждено", compared=True)["total"] == 900000
    login("manager")
    button("Расчёт")
    send("approve", reason="Подтверждаю")
    button("Обращения")
    send("rule", ruling="Без изменения цены")
    send("revoke", reason="Доверенность отозвана")
    send(
        "reply", status=422, to="Представитель", confirm=True, reason="По доверенности"
    )
    send("reply", to="Заявитель", confirm=True, reason="Представитель утратил право")
    button("Финансы")
    send("grant_right", share="1", reason="Собственник")
    fin()
    send("allocate")
    send("order")
    fin("checker")
    send("verify")
    fin()
    send("send")
    send("bank", effective="2027-03-25")
    login("lawyer")
    button("Срезы")
    send("recovery", amount=20000, debtor="Тест", basis="Залив")
    fin()
    button("Срезы")
    send("receipt", amount=9000, ref="R-1", effective="2027-03-30")
    send("apply_receipt")
    for mode, expected in [("Известно тогда", 0), ("Пересчитано", 900000)]:
        assert (
            send("report", cutoff="2027-03-31", mode=mode)["totals"]["Поступило"]
            == expected
        )
    login("control")
    button("История")
    with page.expect_download() as download:
        page.get_by_text("Скачать архив с описью").click()
    assert download.value.failure() is None
    import json
    import zipfile

    with zipfile.ZipFile(download.value.path()) as z:
        manifest = json.loads(z.read("manifest.json"))
        assert manifest["id"] == cid and manifest["stage"] == 2
        assert len(manifest["orders"]) == 5 and len(manifest["calcs"]) == 3
        assert (
            manifest["calcs"][0]["author"] == "adjuster"
            and manifest["calcs"][-1]["author"] == "reviewer"
        )
        evidence = next(f for f in manifest["files"] if f["name"] == "evidence.txt")
        assert str(evidence["id"]) == evidence_id
        assert z.read("files/" + evidence["sha"]) == b"evidence"
        assert z.read("files/" + manifest["files"][0]["sha"]) == b"rights"
        assert all("account" not in x for x in manifest["orders"])
        assert manifest["letters"][-1]["address"] == "new@example.invalid"
        assert manifest["reports"][-1]["body"]["late"]
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    print("КЛ38 UI OK")
    page.set_viewport_size({"width":1440,"height":920})
    login("manager")
    button("Срезы")
    page.get_by_text("Требование возврата переплаты", exact=True).click()
    send("overpayment",amount=1500,reason="Исправление износа")
    expect(page.get_by_text("Переплата · платёж",exact=False)).to_be_visible()
    fin()
    result = send("reconcile")
    assert result["issues"] == [] and result["commitment"] == 0
    page.get_by_text("Пересмотреть оценку", exact=True).click()
    send("reserve", amount=12000, component="Эксперт",reason="Уточнение")
    page.get_by_text("Перевод между компонентами",exact=True).click()
    send("transfer",source="Эксперт",target="Юрист",amount=7000,reason="Счёт")
    page.get_by_text("Отменить перенос",exact=True).click()
    send("reverse",reason="Сторно ошибочного переноса")
    expect(page.get_by_text("Сторно",exact=True)).to_have_count(2)
    print("Accounting UI OK")
    browser.close()
