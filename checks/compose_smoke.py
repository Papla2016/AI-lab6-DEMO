"""Loopback-only test. Creates one new synthetic claim in a running Compose QA stack."""
import os
import time
from uuid import uuid4

import httpx
from playwright.sync_api import expect, sync_playwright


def verify(client):
    def login(role):
        response = client.post("/api/login", json={"login": role, "password": "demo17"})
        response.raise_for_status()
        client.headers["X-CSRF"] = response.json()["csrf"]

    login("intake")
    assert client.get("/api/me").json()["bank_async"]
    response = client.post("/api/cases", json={
        "contact": "check@example.invalid", "description": "Стенд · залив офиса",
        "external": str(uuid4()), "received": "2027-03-16", "start": "2027-03-15",
    })
    response.raise_for_status()
    cid = response.json()["id"]
    path = "/api/cases/" + cid

    def snapshot():
        return client.get(path).raise_for_status().json()

    def run(op, **params):
        r = client.post(path + "/" + op, json={**params, "rev": snapshot()["rev"]})
        if not r.is_success:
            raise AssertionError((op, r.status_code, r.text))
        return r.json()

    upload = client.post("/api/upload/" + cid, files={"files": ("test.txt", b"Authority")})
    assert upload.json()[0]["result"] == "Принят"
    login("adjuster")
    run("policy", number="P-" + cid, reason="Стенд")
    run("participant", person="Получатель", role="Получатель", basis="Право",
        since="2025-01-01", until="2035-01-01")
    run("assign", expert="expert", reason="Стенд")
    login("expert")
    run("act", visit="2027-03-18", facts="Вода", statement="Залив", cause="Стояк",
        lines=[{"qty": 1, "unit": "шт", "price": 260000, "object": "Помещение", "name": "Потолок"}])
    login("adjuster")
    run("calculate", act=snapshot()["acts"][0]["id"],
        lines=[{"included": True, "price": 260000, "reason": "Проверено"}])
    login("manager")
    run("approve", reason="Согласовано")
    d = snapshot()
    rid = run("grant_right", participant=str(d["participants"][0]["id"]),
              file=str(d["files"][0]["id"]), share="1", reason="Подтверждено")["id"]
    login("finance")
    run("allocate", parts=[{"recipient": "Получатель", "right": rid, "share": 1}])
    aid = str(snapshot()["allocations"][0]["id"])
    scenarios = ["declined", "returned", "delayed", "paid", "duplicate"]
    orders = {s: run("order", allocation=aid, intent=str(uuid4()), account="TEST-1",
                     amount=40000)["id"] for s in scenarios}
    login("checker")
    for oid in orders.values():
        run("verify", id=oid)
    login("finance")
    for s in scenarios[:-1]:
        run("send", id=orders[s], scenario=s)
    # The final operation is submitted through the browser, never through an API shortcut.
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
        page = browser.new_page(viewport={"width": 1440, "height": 920})
        page.set_default_timeout(10000)
        page.goto(str(client.base_url))
        page.select_option("[name=login]", "finance")
        page.fill("[name=password]", "demo17")

        def click(text):
            page.get_by_role("button", name=text, exact=True).first.click()

        click("Войти")
        click("Реестр дел")
        page.fill("#registry-query", cid)
        click("Найти")
        expect(page.locator(".register-table tbody tr")).to_have_count(1)
        click(cid)
        click("Финансы")
        assert page.locator("form[data-op=bank]").count() == 0
        # The previous confirmations can advance the revision during navigation.
        for _ in range(3):
            page.select_option("form[data-op=send] [name=scenario]", "duplicate")
            with page.expect_response(lambda r: r.url.endswith("/send")) as event:
                click("Отправить в банк · MOCK")
            if event.value.status == 200:
                break
            assert event.value.status == 409
            with page.expect_response(lambda r: r.url.endswith(path)):
                click("Обновить")
        else:
            raise AssertionError("Не удалось отправить из карточки")
        for _ in range(80):
            d = snapshot()
            if len(d["exchange"]) == 5 and all(q["state"] == "Завершено" for q in d["exchange"]):
                break
            time.sleep(0.6)
        assert [x["state"] for x in d["orders"]] == ["Отказ"] + ["Проведено"] * 4
        assert [x["processed"] for x in d["exchange"]] == [1, 2, 1, 1, 2]
        assert [x["amount"] for x in d["returns"]] == [4000000]
        assert sum(m["amount"] for m in d["ledger"] if m["kind"] == "Оплата") == -16000000
        assert d["balances"][0]["value"] == 8500000
        click("Обновить статус обмена")
        expect(page.get_by_role("heading", name="Возвраты банка")).to_be_visible()
        expect(page.get_by_text("Завершено", exact=True)).to_have_count(5)
        browser.close()
    print("Compose MOCK OK", cid, "5 orders, 4 payments, 1 decline, 1 return, reserve 85000")


if __name__ == "__main__":
    port = int(os.getenv("OPORA_PORT", "8017"))
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as client:
        verify(client)
