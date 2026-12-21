from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.repositories import SQLiteAnalysisRepository


def test_workflow(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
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
    # Standalone AppTest views have no navigation registry for cross-page links.
    monkeypatch.setattr("streamlit.page_link", lambda *args, **kwargs: None)
    dashboard = AppTest.from_file("views/dashboard.py", default_timeout=40).run()
    assert not dashboard.exception
    assert "Phân bố chi tiêu" in dashboard.subheader.values
    dashboard.selectbox[1].select_index(1).run()
    assert not dashboard.exception and dashboard.dataframe[-1].value.Cluster.nunique() == 1
    app.date_input[0].set_value(app.date_input[0].value.replace(month=2)).run()
    app.button[0].click().run()
    app.button[1].click().run()
    assert len(db.list_runs()) == 2
    for page in [
        "views/dashboard.py",
        "views/comparison.py",
        "views/history.py",
        "views/customers.py",
        "views/repurchase.py",
    ]:
        app = AppTest.from_file(page, default_timeout=40).run()
        assert not app.exception and not app.error
        if page == "views/dashboard.py":
            assert "Tỷ trọng khách hàng qua các kỳ" in app.subheader.values
        else:
            assert app.title
    customers_view = AppTest.from_file("views/customers.py", default_timeout=40).run()
    customers_view.text_input[0].input("C10001").run()
    assert not customers_view.exception and len(customers_view.dataframe) >= 2
    history = AppTest.from_file("views/history.py", default_timeout=40).run()
    assert history.button[-1].disabled
    history.checkbox[-1].check().run()
    history.button[-1].click().run()
    assert not history.exception and len(db.list_runs()) == 1
