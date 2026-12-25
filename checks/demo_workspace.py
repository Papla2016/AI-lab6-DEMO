"""Generate a fresh synthetic workspace through actual application commands."""
import json
import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from checks.calendar17 import april
from checks.package import populate
from opora.app import create


def generate(home):
    # Refuses existing directory; preserves the four Appendix A cases as before.
    populate(home)
    results = []
    with april(), TestClient(create(home)) as client:
        def login(role):
            response = client.post("/api/login", json={
                "login": role, "password": os.getenv("OPORA_PASSWORD", "demo17"),
            })
            response.raise_for_status()
            client.headers["X-CSRF"] = response.json()["csrf"]

        def get(path):
            response = client.get(path)
            response.raise_for_status()
            return response.json()

        def run(cid, op, **data):
            path = "/api/cases/" + cid
            response = client.post(path + "/" + op, json={
                "rev": get(path)["rev"], **data,
            })
            response.raise_for_status()
            return response.json()

        objects = ["Квартира", "Частный дом", "Склад", "Офис", "Магазин", "Мастерская"]
        for i in range(18):
            login("intake")
            day = f"2027-03-{15 + i % 10:02d}"
            r = client.post("/api/cases", json={
                "contact": f"workspace-{i+1}@example.invalid",
                "description": objects[i % len(objects)] + " · залив помещения",
                "received": day, "start": day, "end": day, "external": f"workspace-17-{i+1}",
            })
            r.raise_for_status()
            cid = r.json()["id"]
            stage = i % 6
            if stage:
                login("adjuster")
                run(cid, "policy", number="OFFLINE" if stage == 1 else "P-" + cid,
                    reason="Проверка условий синтетического договора")
            if stage >= 3:
                run(cid, "assign", expert="expert", reason="Осмотр следов протечки")
            if stage >= 4:
                login("expert")
                upload = client.post("/api/upload/" + cid,
                                     files={"files": ("act.txt", f"Act {i}".encode())})
                upload.raise_for_status()
                assert upload.json()[0]["result"] == "Принят"
                run(cid, "act", facts="Следы воды", statement="Протечка",
                    cause="Вода", visit=day, lines=[{
                        "name": "Отделка", "unit": "шт", "qty": 1,
                        "price": 45000 + i * 12000, "object": "Помещение",
                    }])
                login("adjuster")
                run(cid, "calculate", act=get("/api/cases/" + cid)["acts"][0]["id"],
                    lines=[{"price": 45000 + i * 12000, "included": True,
                            "reason": "Проверено по учебному акту"}])
            if stage == 5:
                login("manager")
                run(cid, "approve", reason="Согласование синтетического расчёта")
            login("manager")
            results.append({"id": cid, "status": get("/api/cases/" + cid)["status"]})
        data = get("/api/registry?size=100")
        assert data["scope_total"] == 22
        assert data["total"] == 22
        assert sum(x["count"] for x in data["statuses"]) == 22
        print("Синтетический рабочий набор:", data["statuses"])
    (home / "workspace.json").write_text(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Использование: python -m checks.demo_workspace НОВЫЙ_КАТАЛОГ")
    generate(Path(sys.argv[1]))
