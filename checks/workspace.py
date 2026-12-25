"""Workplace checks on isolated synthetic data, started by run_browser.sh."""
import os
from playwright.sync_api import sync_playwright, expect


def verify():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
        page = browser.new_page(viewport={"width": 1440, "height": 920})
        page.set_default_timeout(5000)
        calls, errors = [], []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("request", lambda r: calls.append(r.url) if "/api/cases/" in r.url else None)
        page.goto(os.environ["OPORA_URL"])
        page.select_option("[name=login]", "finance")
        page.fill("[name=password]", "demo17")
        page.get_by_role("button", name="Войти").click()
        expect(page.locator(".dashboard-metric")).to_have_count(4)
        page.set_viewport_size({"width": 390, "height": 844})
        if calls or not page.locator(".tag").is_visible():
            raise AssertionError((calls, "MOCK visible", page.locator(".tag").is_visible()))
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.set_viewport_size({"width": 1440, "height": 920})

        def click(text):
            page.get_by_role("button", name=text, exact=True).first.click()

        def login(login_name):
            click("Выйти")
            page.select_option("[name=login]", login_name)
            page.fill("[name=password]", "demo17")
            click("Войти")
            expect(page.locator(".dashboard-metric")).to_have_count(4)

        click("Платежи")
        expect(page.get_by_role("heading", name="Платежи")).to_be_visible()
        click("Отчётность")
        expect(page.get_by_text("Резерв", exact=True).first).to_be_visible()
        login("manager")
        click("Реестр дел")
        click("CL17004")
        click("Задачи")
        page.fill('[name=title]', "Сверить опись учебного пакета")
        page.select_option('form[data-op=task] [name=assignee]', "reviewer")
        page.fill('[name=due]', "2027-03-01")
        click("Назначить задачу")
        expect(page.get_by_text("Сверить опись учебного пакета", exact=True)).to_be_visible()
        page.fill('form[data-op=handover] [name=reason]',"Отпуск")
        click("Передать дело")
        expect(page.get_by_text("Передачи дела",exact=True)).to_be_visible()
        login("reviewer")
        click("Мои задачи")
        expect(page.get_by_text("Сверить опись учебного пакета", exact=True)).to_be_visible()
        click("CL17004")
        page.fill('form[data-op=accept_work] [name=reason]',"Проверено")
        click("Подтвердить приём")
        expect(page.get_by_role("button",name="Подтвердить приём")).to_have_count(0)
        page.fill('form[data-op=complete] [name=reason]', "Документы сверены")
        click("Завершить задачу")
        expect(page.get_by_text("Документы сверены", exact=True)).to_be_visible()
        click("Документы")
        expect(page.get_by_role("heading", name="Документы")).to_be_visible()
        login("intake")
        click("Реестр дел")
        click("CL17004")
        click("Материалы")
        for version in (1, 2):
            if version == 2:
                page.get_by_text("Добавить новую версию", exact=True).click()
                page.fill('form[data-op=revision] [name=reason]', "Заверенная копия")
            op = "upload" if version == 1 else "revision"
            page.locator(f'form[data-op={op}] [name=files]').set_input_files(
                {"name": "report.txt", "mimeType": "text/plain", "buffer": str(version).encode()}
            )
            click("Принять материалы" if version == 1 else "Сохранить версию")
            expect(page.locator("a",has_text="report.txt")).to_have_count(version)
        expect(page.get_by_text("Заверенная копия", exact=False)).to_be_visible()
        click("Справочная очередь")
        page.fill('form[data-op=inquiry] [name=text]',"Вопрос о другом страховании")
        click("Принять обращение")
        expect(page.get_by_text("Вопрос о другом страховании",exact=True)).to_be_visible()
        login("manager")
        click("Справочная очередь")
        page.fill('form[data-op=answer_inquiry] [name=reason]',"Передано по профилю")
        click("Завершить обращение")
        expect(page.get_by_text("Передано по профилю",exact=True)).to_be_visible()
        assert not errors, errors
        browser.close()
        print("Workspace privacy and mobile MOCK OK")


if __name__ == "__main__":
    verify()
