import json, logging, os, tempfile
from pathlib import Path
logging.basicConfig(level=logging.INFO)

tmp = Path(tempfile.mkdtemp())
os.environ["DATABASE_URL"] = f"sqlite:///{tmp/'t.db'}"
os.environ["MEDIA_DIR"] = str(tmp/"media")
os.environ["EXPORT_DIR"] = str(tmp/"exports")
os.environ["WORK_DIR"] = str(tmp/"data")

from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.db import get_db, get_session_factory, init_db
from app.models import Script, Topic
from app.schemas import Scene
from app.video.provider import FakeMediaProvider, get_provider
from app.api.videos import router as videos_router
from app.api.publish import router as publish_router

init_db()

app = FastAPI()
app.include_router(videos_router, prefix="/api")
app.include_router(publish_router, prefix="/api")

def _override_db():
    session = next(get_db())
    try:
        yield session
    finally:
        session.close()

app.dependency_overrides[get_db] = _override_db
app.dependency_overrides[get_provider] = lambda: FakeMediaProvider(work_dir=tmp/"fake")

client = TestClient(app)
session = get_session_factory()()
scenes = [
    Scene(index=1, duration=4, narration="先说结论，这条消息跟你有关。", on_screen_text="先说结论",
          visual_prompt="竖屏特写，笔记本电脑屏幕亮着代码界面", ambience="安静的室内环境音", sfx="提示音"),
    Scene(index=2, duration=5, narration="第一件事是省时间。", on_screen_text="两点说清楚",
          visual_prompt="竖屏中景，主角指向屏幕", ambience="室内环境音"),
    Scene(index=3, duration=4, narration="你最想先试哪一个？", on_screen_text="你会先试哪个",
          visual_prompt="竖屏近景，主角对镜头说话", ambience="室内环境音"),
]
topic = Topic(hotspot_id=1, title="t", status="approved")
session.add(topic); session.flush()
script = Script(topic_id=topic.id, title="调试脚本", body="正文", tags=["AI"], scenes=[s.model_dump() for s in scenes])
session.add(script); session.commit()

created = client.post("/api/videos/jobs", json={"script_id": script.id})
print("CREATED", created.status_code, created.json())
job_id = created.json()["id"]
for i in range(6):
    resp = client.post(f"/api/videos/jobs/{job_id}/advance")
    data = resp.json()
    print("ADVANCE", i, resp.status_code, json.dumps(data, ensure_ascii=False))
    if data["status"] in ("completed", "partial", "failed"):
        break
