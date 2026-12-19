from streamlit.testing.v1 import AppTest
from src.repositories import SQLiteAnalysisRepository


def test_workflow(tmp_path, monkeypatch):
    path = tmp_path / "demo.db"
    monkeypatch.setenv("CREDITSEG_DB", str(path))
    db = SQLiteAnalysisRepository(path)
    app = AppTest.from_file("app.py", default_timeout=40).run()
    assert not app.exception
    app = AppTest.from_file("views/analysis.py", default_timeout=40).run()
    assert not app.exception
    app.button[0].click().run()
    assert not app.exception
    app.button[1].click().run()
    app.run()
    assert len(db.list_runs()) == 1
    app.date_input[0].set_value(app.date_input[0].value.replace(month=2)).run()
    app.button[0].click().run()
    app.button[1].click().run()
    assert len(db.list_runs()) == 2
    for page in ["app.py", "views/comparison.py", "views/history.py", "views/customers.py"]:
        app = AppTest.from_file(page, default_timeout=40).run()
        assert not app.exception and not app.error
        assert app.title
    app.text_input[0].input("C10001").run()
    assert not app.exception and len(app.dataframe) >= 2
    history = AppTest.from_file("views/history.py", default_timeout=40).run()
    assert history.button[-1].disabled
    history.checkbox[-1].check().run()
    history.button[-1].click().run()
    assert not history.exception and len(db.list_runs()) == 1
