import logging, tempfile, os
from pathlib import Path
logging.basicConfig(level=logging.INFO)

tmp = Path(tempfile.mkdtemp())
os.environ["DATABASE_URL"] = f"sqlite:///{tmp/'t.db'}"
os.environ["MEDIA_DIR"] = str(tmp/"media")
os.environ["EXPORT_DIR"] = str(tmp/"exports")
os.environ["WORK_DIR"] = str(tmp/"data")

from app.db import get_session_factory, init_db
from app.models import Script, Topic, VideoJob
from app.schemas import Scene
from app.video import advance_job, init_scene_status
from app.video.provider import FakeMediaProvider

init_db()
session = get_session_factory()()

scenes = [
    Scene(index=1, duration=4, narration="先说结论，这条消息跟你有关。", on_screen_text="先说结论",
          visual_prompt="竖屏特写，笔记本电脑屏幕亮着代码界面", ambience="安静的室内环境音", sfx="提示音"),
    Scene(index=2, duration=5, narration="第一件事是省时间。", on_screen_text="两点说清楚",
          visual_prompt="竖屏中景，主角指向屏幕", ambience="室内环境音"),
]
topic = Topic(hotspot_id=1, title="t", status="approved")
session.add(topic)
session.flush()
script = Script(topic_id=topic.id, title="调试脚本", body="正文", tags=["AI"], scenes=[s.model_dump() for s in scenes])
session.add(script)
session.commit()

job = VideoJob(script_id=script.id, model="MiniMax-H3", resolution="768P", ratio="9:16", status="pending",
               scene_status=init_scene_status(scenes))
session.add(job)
session.commit()

provider = FakeMediaProvider(work_dir=tmp/"fake")
for round_no in range(6):
    info = advance_job(job, provider, session)
    session.commit()
    print("ROUND", round_no, info)
    print("  job.status", job.status, "job.error", job.error)
    for st in job.scene_status:
        print("   ", st)
    if job.status in ("completed", "partial", "failed"):
        break
session.close()
