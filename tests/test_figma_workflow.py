import json
import shutil
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from scripts.artifact import ArtifactStore
from scripts.figma_fetcher import FigmaError, figma_design_key
from web.routers import tasks


DESIGN = "https://www.figma.com/design/WorkBench01/Fixture?node-id=12-34"
COMPONENT = {"path": "src/App.vue", "content": "<template><p>Fixture</p></template>"}


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(tasks.router)
    with TestClient(app) as client:
        yield client


class FixtureBrowser:
    id = "fixture-session"
    design_url = DESIGN

    def snapshot(self):
        return {"url": self.design_url, "login": "ok", "alive": True}

    def figma_view(self, key):
        assert key == "WorkBench01"
        return {"layers": [{"name": "Fixture title", "x": 80, "y": 115}],
                "canvases": [], "frame": b"fixture"}

    def figma_select(self, key, x, y, mode, pointer):
        assert (key, x, y, mode) == ("WorkBench01", 80, 115, "layer")
        pointer("move")
        pointer("click")
        return {"panel": ["Fixture title", "16px", "#334455"]}


class FixtureAI:
    mode = "fixture"
    _extract_json = staticmethod(json.loads)

    def __init__(self, config):
        self.config = config

    def complete_text(self, prompt, *, max_tokens, images):
        assert "Fixture title" in prompt
        assert images and images[0]["data_uri"].startswith("data:image/jpeg;base64,")
        return {"text": '{"targets":[{"id":0},{"id":0},{"id":9}]}'}

    def complete(self, prompt, system, *, max_tokens, on_delta):
        assert "16px" in prompt and "#334455" in prompt
        result = {"files": [COMPONENT], "preview_entry": COMPONENT["path"]}
        on_delta("content", json.dumps(result))
        return result


@pytest.mark.parametrize("use_mcp", [False, True])
def test_auto_figma_selection_streams_into_code_and_saves_preview_entry(client, tmp_path, use_mcp):
    store = ArtifactStore(tmp_path)
    tool_specs = [{"name": "fixture", "description": "Fixture data"}] if use_mcp else []
    with (
        patch.object(tasks.browser_manager, "get", return_value=FixtureBrowser()),
        patch.object(tasks, "_load_settings", return_value={}),
        patch.object(tasks, "_pipeline_config", return_value={"ai": {}}),
        patch.object(tasks, "_mcp_toolkit", return_value=(tool_specs, lambda *_: "")),
        patch.object(tasks, "AIModel", FixtureAI),
        patch.object(tasks, "_astore", return_value=store),
    ):
        response = client.post("/api/tasks/reqdev/stream", json={
            "figma_url": DESIGN, "figma_session": FixtureBrowser.id, "framework": "Vue 3 + TypeScript",
        })
    assert response.status_code == 200
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    assert [event["type"] for event in events] == [
        "phase", "pointer", "pointer", "inspection", "phase", "delta", "done",
    ]
    assert [events[1]["action"], events[2]["action"]] == ["move", "click"]
    assert events[-1]["result"]["ok"]
    artifact = store.get(events[-1]["result"]["artifact"]["id"])
    assert artifact["preview_entry"] == COMPONENT["path"]
    assert artifact["files"][0]["content"] == COMPONENT["content"]
    assert artifact["figma_url"] == DESIGN and artifact["status"] == "pending"


def test_vision_model_failure_falls_back_to_main_model(client, tmp_path):
    """视觉模型名在网关不存在时，主模型应带图接手，而不是整条取稿 422 中断。"""
    class BrokenVisionAI(FixtureAI):
        def complete_text(self, prompt, *, max_tokens, images):
            return {"text": "", "error": "网关返回 HTTP 422（http HTTP 422，0.5s）"}

    used_models = []

    def make_ai(cfg):
        used_models.append(cfg.get("model"))
        return BrokenVisionAI(cfg) if cfg.get("model") == "bad-vision" else FixtureAI(cfg)

    store = ArtifactStore(tmp_path)
    with (
        patch.object(tasks.browser_manager, "get", return_value=FixtureBrowser()),
        patch.object(tasks, "_load_settings", return_value={}),
        patch.object(tasks, "_pipeline_config",
                     return_value={"ai": {"vision_model": "bad-vision", "model": "main"}}),
        patch.object(tasks, "_mcp_toolkit", return_value=([], lambda *_: "")),
        patch.object(tasks, "AIModel", make_ai),
        patch.object(tasks, "_astore", return_value=store),
    ):
        response = client.post("/api/tasks/reqdev/stream", json={
            "figma_url": DESIGN, "figma_session": FixtureBrowser.id, "framework": "Vue 3 + TypeScript",
        })
    assert response.status_code == 200
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    assert events[-1]["type"] == "done" and events[-1]["result"]["ok"]
    assert used_models[:2] == ["main", "bad-vision"]
    assert any(e.get("message") == "视觉模型不可用，改用主模型识别节点" for e in events)
    assert any(e["type"] == "inspection" for e in events)


@pytest.mark.parametrize("url", [
    "http://www.figma.com/design/WorkBench01/Fixture",
    "https://www.figma.com.example/design/WorkBench01/Fixture",
    "https://www.figma.com/proto/WorkBench01/Fixture",
])
def test_agent_rejects_urls_outside_figma_design_pages(url):
    with pytest.raises(FigmaError):
        figma_design_key(url)


@pytest.mark.parametrize("framework,path,component,expected", [
    ("Vue 3 + TypeScript", "App.vue",
     '<template><p class="card">Vue preview</p></template><style scoped>.card{color:red}</style>',
     "Vue preview"),
    ("React + TypeScript", "App.tsx",
     'import "./style.css"; export default function App(){ return <p className="card">React preview</p> }',
     "React preview"),
])
def test_preview_compiles_the_generated_component(client, framework, path, component, expected):
    if not shutil.which("node") or not (tasks.PROJECT_ROOT / "frontend/node_modules/esbuild").is_dir():
        pytest.skip("Preview compiler dependencies are not installed")
    result = client.post("/api/tasks/reqdev/preview", json={
        "framework": framework, "entry": path,
        "files": [{"path": path, "content": component},
                  {"path": "style.css", "content": ".card{color:red}"}],
    })
    assert result.status_code == 200, result.text[:500]
    assert expected in result.json()["js"]
    assert "color:red" in result.json()["css"]
