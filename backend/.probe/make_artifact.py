"""Build one real package with the fake provider and dump the archive listing."""
import io, json, os, shutil, subprocess, tempfile, zipfile
from pathlib import Path

tmp = Path("/workspace/xhs-pla/backend/.probe/artifact")
shutil.rmtree(tmp, ignore_errors=True)
tmp.mkdir(parents=True, exist_ok=True)
os.environ["DATABASE_URL"] = f"sqlite:///{tmp/'t.db'}"
os.environ["MEDIA_DIR"] = str(tmp/"media")
os.environ["EXPORT_DIR"] = str(tmp/"exports")
os.environ["WORK_DIR"] = str(tmp/"data")

from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.db import get_db, init_db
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
session = next(get_db())
scenes = [
    Scene(index=1, duration=4, narration="先说结论，这条消息跟你有关。", on_screen_text="先说结论",
          visual_prompt="竖屏特写，笔记本电脑屏幕亮着代码界面", ambience="安静的室内环境音，远处轻微键盘声",
          sfx="轻微的提示音", continuity="固定主角：28 岁女性，米白色针织衫"),
    Scene(index=2, duration=5, narration="第一件事是省时间，第二件事是稳不稳。", on_screen_text="两点说清楚",
          visual_prompt="竖屏中景，主角指向屏幕上的对比表格", ambience="室内环境音"),
    Scene(index=3, duration=4, narration="你最想先试哪一个？评论区告诉我。", on_screen_text="你会先试哪个",
          visual_prompt="竖屏近景，主角对镜头说话", ambience="室内环境音"),
]
topic = Topic(hotspot_id=1, title="t", status="approved")
session.add(topic); session.flush()
script = Script(topic_id=topic.id, title="这条 AI 消息，跟你有关系吗？", body="先说结论：\n这条消息跟你有关。\n你最想先试哪一个？",
               tags=["AI速递", "效率提升", "AI工具", "职场"], style_profile_id="xhs_ai_tech",
               scenes=[s.model_dump() for s in scenes])
session.add(script); session.commit()

pkg = client.post("/api/publish/packages", json={"script_id": script.id})
print("PACKAGE", pkg.status_code, json.dumps(pkg.json(), ensure_ascii=False)[:600])
export = client.get(f"/api/publish/packages/{pkg.json()['id']}/export")
print("EXPORT", export.status_code, export.headers.get("content-type"), export.headers.get("content-disposition"))
archive = Path(tmp/"export.zip")
archive.write_bytes(export.content)
with zipfile.ZipFile(archive) as zf:
    for info in zf.infolist():
        print(f"  {info.filename:20s} {info.file_size:>9d} bytes")
    print("--- 发布说明.md ---")
    print(zf.read("发布说明.md").decode("utf-8"))
    print("--- tags.txt ---")
    print(zf.read("tags.txt").decode("utf-8"))

video = Path(pkg.json()["video_path"])
probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "stream=width,height,codec_name:format=duration", "-of", "default=nw=1", str(video)],
                       capture_output=True, text=True)
print("VIDEO", video, probe.stdout)
subprocess.run(["ffmpeg", "-y", "-ss", "1.5", "-i", str(video), "-frames:v", "1",
                str(tmp/"frame.png")], capture_output=True, text=True)
print("frame written", (tmp/"frame.png").exists())
