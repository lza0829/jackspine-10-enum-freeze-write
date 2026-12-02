"""测试公共隔离：每个用例把 app.db 的库路径指到 pytest 临时目录。

不改动既有 test_插脊枚举.py 自带的清台/播种流程；它的 seed.初始化库()
会经由被 patch 的 app.db.连接() 落到本用例临时库。
"""
import pytest


@pytest.fixture(autouse=True)
def _每测临时库(tmp_path, monkeypatch):
    import app.db as dbmod

    monkeypatch.setattr(dbmod, "数据目录", tmp_path)
    monkeypatch.setattr(dbmod, "库路径", tmp_path / "插脊.db")
    yield
